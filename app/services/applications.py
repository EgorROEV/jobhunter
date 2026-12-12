"""Поиск вакансий и отправка откликов (разделы 5.4, 5.5 ТЗ)."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Application, PlatformAccount, Resume, User, Vacancy
from app.services import limits
from app.services.ai import AIService
from app.services.platforms import get_adapter
from app.services.platforms.base import PlatformAdapter, VacancyData, VacancyFilter
from app.services.users import log

logger = logging.getLogger(__name__)


@dataclass
class SendOutcome:
    application: Application
    limit: limits.LimitStatus
    vacancy: Vacancy

    @property
    def status(self) -> str:
        return self.application.status


async def upsert_vacancy(session: AsyncSession, data: VacancyData) -> Vacancy:
    vacancy = await session.scalar(
        select(Vacancy).where(
            Vacancy.platform == data.platform, Vacancy.external_id == data.external_id
        )
    )
    if vacancy is None:
        vacancy = Vacancy(platform=data.platform, external_id=data.external_id, title=data.title)
        session.add(vacancy)
        try:
            await session.flush()
        except IntegrityError:
            await session.rollback()
            vacancy = await session.scalar(
                select(Vacancy).where(
                    Vacancy.platform == data.platform, Vacancy.external_id == data.external_id
                )
            )
            assert vacancy is not None
    vacancy.title = data.title or vacancy.title
    vacancy.company = data.company
    vacancy.salary = data.salary
    vacancy.currency = data.currency or "RUB"
    vacancy.url = data.url
    vacancy.description = data.description
    vacancy.region = data.region
    vacancy.employment = data.employment
    vacancy.schedule = data.schedule
    vacancy.published_at = data.published_at if isinstance(data.published_at, datetime) else None
    vacancy.raw = data.raw or {}
    await session.commit()
    return vacancy


async def search_vacancies(
    session: AsyncSession,
    user: User,
    flt: VacancyFilter,
    *,
    platforms: list[str] | None = None,
    limit: int | None = None,
) -> list[Vacancy]:
    """Ищет вакансии по подключённым площадкам и сохраняет их в БД."""
    accounts = {
        account.platform: account
        for account in (
            await session.scalars(select(PlatformAccount).where(PlatformAccount.user_id == user.id))
        ).all()
    }
    targets = platforms or [p for p in ("hh", "superjob", "trudvsem", "demo") if p in accounts] or ["demo"]
    if "demo" not in targets and not accounts:
        targets = ["demo"]

    limit = limit or flt.limit
    found: list[Vacancy] = []
    for platform in targets:
        adapter = get_adapter(platform)
        try:
            items = await adapter.search(flt, limit=limit)
        except Exception as exc:  # noqa: BLE001 - площадка не должна ронять поиск
            logger.warning("search on %s failed: %s", platform, exc)
            items = []
        finally:
            await adapter.close()
        for item in items:
            found.append(await upsert_vacancy(session, item))
        if len(found) >= limit:
            break
    return found[:limit]


async def prepare_texts(
    user: User,
    vacancy: Vacancy,
    ai: AIService | None = None,
    resume: Resume | None = None,
) -> tuple[str, str]:
    """Готовит текст резюме (без выдумок) и сопроводительное письмо под вакансию."""
    ai = ai or AIService()
    if resume is not None:
        resume_text = resume.content
        cover = resume.cover_letter or await ai.generate_cover_letter(
            user.profile_dict(), vacancy_data(vacancy)
        )
        return resume_text, cover
    generated = await ai.generate_resumes(user.profile_dict(), vacancy_data(vacancy), count=1)
    return generated[0].content, generated[0].cover_letter or ""


def vacancy_data(vacancy: Vacancy) -> dict:
    return {
        "title": vacancy.title,
        "company": vacancy.company,
        "salary": vacancy.salary,
        "description": vacancy.description,
        "region": vacancy.region,
        "employment": vacancy.employment,
        "schedule": vacancy.schedule,
        "url": vacancy.url,
    }


async def send_application(
    session: AsyncSession,
    user: User,
    vacancy: Vacancy,
    *,
    resume: Resume | None = None,
    cover_letter: str | None = None,
    auto: bool = False,
    adapter: PlatformAdapter | None = None,
) -> SendOutcome:
    """Отправляет отклик с учётом дневного лимита и подключённых аккаунтов."""
    status_before = await limits.get_status(session, user)
    if status_before.exhausted:
        raise LimitExceededError(status_before)

    account = await session.scalar(
        select(PlatformAccount).where(
            PlatformAccount.user_id == user.id, PlatformAccount.platform == vacancy.platform
        )
    )
    adapter = adapter or get_adapter(vacancy.platform)
    if resume is not None:
        resume_text, cover = await prepare_texts(user, vacancy, resume=resume)
    else:
        resume_text, cover = await prepare_texts(user, vacancy)
    cover = cover_letter or cover or None
    raw = dict(vacancy.raw or {})
    token = None
    if account and account.access_token:
        if vacancy.platform == "hh":
            from app.services.platforms.hh_oauth import ensure_access_token

            token = await ensure_access_token(session, account)
            hh_resume_id = (account.meta or {}).get("hh_resume_id")
            if hh_resume_id and not raw.get("_hh_resume_id"):
                raw["_hh_resume_id"] = str(hh_resume_id)
        else:
            from app.crypto import decrypt

            token = decrypt(account.access_token)
    data = VacancyData(
        platform=vacancy.platform,
        external_id=vacancy.external_id,
        title=vacancy.title,
        company=vacancy.company,
        salary=vacancy.salary,
        url=vacancy.url,
        description=vacancy.description,
        raw=raw,
    )
    try:
        result = await adapter.apply(token, data, resume_text, cover)
    except Exception as exc:  # noqa: BLE001 - ошибка площадки не должна терять отклик
        logger.exception("apply failed on %s", vacancy.platform)
        result = type("R", (), {"ok": False, "status": "failed", "error": str(exc), "external_id": None})()
    finally:
        await adapter.close()

    application = Application(
        user_id=user.id,
        vacancy_id=vacancy.id,
        resume_id=resume.id if resume else None,
        status=result.status,
        sent_at=datetime.now(timezone.utc) if result.status == "sent" else None,
        error=result.error,
        auto=auto,
        message=cover or result.message,
    )
    session.add(application)
    await session.flush()

    if result.status == "sent":
        await limits.try_consume(session, user)
    else:
        await session.commit()

    await log(
        session,
        user.id,
        "application_sent" if result.status == "sent" else f"application_{result.status}",
        {"vacancy_id": vacancy.id, "platform": vacancy.platform, "auto": auto},
    )
    await session.commit()

    status_after = await limits.get_status(session, user)
    return SendOutcome(application=application, limit=status_after, vacancy=vacancy)


class LimitExceededError(RuntimeError):
    def __init__(self, status: limits.LimitStatus):
        super().__init__("daily application limit exceeded")
        self.status = status


async def list_applications(
    session: AsyncSession, user: User, limit: int = 20
) -> list[Application]:
    rows = await session.scalars(
        select(Application)
        .where(Application.user_id == user.id)
        .order_by(Application.created_at.desc())
        .limit(limit)
    )
    return list(rows)
