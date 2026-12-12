"""REST API AutoResume (раздел 10 ТЗ)."""
from __future__ import annotations

import html
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy import delete, func, select

from app.api.deps import CurrentUser, DBSession
from app.api.schemas import (
    ApplicationOut,
    ApplicationSendIn,
    AutoApplyIn,
    AutoApplyOut,
    ConsentIn,
    LimitOut,
    PlatformConnectIn,
    PlatformOut,
    ProfileIn,
    ProfileOut,
    ResumeBundleOut,
    ResumeGenerateIn,
    ResumeOut,
    SubscriptionOut,
    TelegramAuthIn,
    TokenOut,
    VacancyOut,
)
from app.config import settings
from app.crypto import encrypt
from app.models import AppSetting, Application, PlatformAccount, Resume, User, Vacancy
from app.plans import get_plan
from app.security import (
    create_access_token,
    verify_login_widget,
    verify_webapp_init_data,
)
from app.services import limits
from app.services.ai import AIService
from app.services.applications import (
    LimitExceededError,
    list_applications,
    search_vacancies,
    send_application,
    upsert_vacancy,
    vacancy_data,
)
from app.services.platforms import PLATFORM_TITLES, get_adapter, supported_platforms
from app.services.platforms.base import VacancyFilter
from app.services.platforms.demo import DemoAdapter
from app.services.platforms.hh_oauth import (
    HHOAuthError,
    build_authorize_url,
    connect_hh_account,
    decode_state,
)
from app.services.subscriptions import cancel_subscription, subscription_info
from app.services.users import give_consent, get_or_create, log, update_profile

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


# --- Авторизация ---------------------------------------------------------
@router.post("/auth/telegram", response_model=TokenOut, tags=["auth"])
async def auth_telegram(payload: TelegramAuthIn, session: DBSession) -> TokenOut:
    telegram_id: int | None = None
    first_name = payload.first_name
    if payload.init_data:
        try:
            data = verify_webapp_init_data(payload.init_data)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=f"initData отклонён: {exc}") from None
        user_json = data.get("user")
        if not user_json:
            raise HTTPException(status_code=401, detail="initData без пользователя")
        import json

        user_info = json.loads(user_json)
        telegram_id = int(user_info["id"])
        first_name = user_info.get("first_name")
        username = user_info.get("username")
    elif payload.hash:
        raw = payload.model_dump(exclude_none=True)
        if not verify_login_widget(raw):
            raise HTTPException(status_code=401, detail="Подпись Telegram Login неверна")
        telegram_id = payload.telegram_id
        username = payload.username
    elif settings.allow_dev_auth and payload.telegram_id:
        telegram_id = payload.telegram_id
        username = payload.username
    else:
        raise HTTPException(status_code=401, detail="Нужен initData или подписанный вход")

    if not telegram_id:
        raise HTTPException(status_code=400, detail="Не удалось определить пользователя")
    user = await get_or_create(
        session, telegram_id, username=payload.username, full_name=first_name, locale="ru"
    )
    if user.is_blocked:
        raise HTTPException(status_code=403, detail="Пользователь заблокирован")
    token = create_access_token(user.id, role=user.role)
    return TokenOut(access_token=token, expires_in=settings.jwt_ttl_minutes * 60)


# --- Профиль -------------------------------------------------------------
def _profile_out(user: User) -> ProfileOut:
    return ProfileOut(
        id=user.id,
        telegram_id=user.telegram_id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        city=user.city,
        desired_position=user.desired_position,
        desired_salary=user.desired_salary,
        experience=user.experience,
        education=user.education,
        skills=user.skills,
        languages=user.languages,
        portfolio=user.portfolio,
        locale=user.locale,
        consent=user.consent_at is not None,
        profile_complete=user.profile_complete,
        autoapply_enabled=user.autoapply_enabled,
        autoapply_interval_minutes=user.autoapply_interval_minutes,
        created_at=user.created_at,
    )


@router.get("/profile", response_model=ProfileOut, tags=["profile"])
async def read_profile(user: CurrentUser) -> ProfileOut:
    return _profile_out(user)


@router.put("/profile", response_model=ProfileOut, tags=["profile"])
async def write_profile(payload: ProfileIn, user: CurrentUser, session: DBSession) -> ProfileOut:
    update_profile(user, payload.model_dump(exclude_unset=True))
    await log(session, user.id, "profile_updated", {})
    await session.commit()
    return _profile_out(user)


@router.post("/profile/consent", response_model=ProfileOut, tags=["profile"])
async def consent(payload: ConsentIn, user: CurrentUser, session: DBSession) -> ProfileOut:
    if payload.consent:
        give_consent(user)
        await log(session, user.id, "consent_given", {})
    else:
        user.consent_at = None
    await session.commit()
    return _profile_out(user)


# --- Площадки ------------------------------------------------------------
def _platform_out(account: PlatformAccount) -> PlatformOut:
    return PlatformOut(
        platform=account.platform,
        title=PLATFORM_TITLES.get(account.platform, account.platform),
        status=account.status,
        is_demo=bool((account.meta or {}).get("demo")),
        external_login=account.external_login,
        connected_at=account.created_at,
        supports_auto_apply=getattr(get_adapter(account.platform), "supports_auto_apply", True),
    )


@router.get("/platforms", response_model=list[PlatformOut], tags=["platforms"])
async def list_platforms(user: CurrentUser, session: DBSession) -> list[PlatformOut]:
    rows = await session.scalars(
        select(PlatformAccount).where(PlatformAccount.user_id == user.id).order_by(PlatformAccount.id)
    )
    return [_platform_out(row) for row in rows.all()]


@router.post("/platforms/connect", response_model=PlatformOut, tags=["platforms"])
async def connect_platform(
    payload: PlatformConnectIn, user: CurrentUser, session: DBSession
) -> PlatformOut:
    platform = payload.platform.lower()
    if platform not in supported_platforms():
        raise HTTPException(status_code=400, detail=f"Неизвестная площадка: {platform}")
    account = await session.scalar(
        select(PlatformAccount).where(
            PlatformAccount.user_id == user.id, PlatformAccount.platform == platform
        )
    )
    meta = payload.meta or {}
    if platform == "demo":
        meta["demo"] = True
    if account is None:
        account = PlatformAccount(user_id=user.id, platform=platform)
        session.add(account)
    account.access_token = encrypt(payload.access_token) if payload.access_token else None
    account.refresh_token = encrypt(payload.refresh_token) if payload.refresh_token else None
    account.external_login = payload.external_login
    account.status = "active"
    account.meta = meta
    await session.flush()
    await log(session, user.id, "platform_connected", {"platform": platform})
    await session.commit()
    return _platform_out(account)


@router.delete("/platforms/{platform}", status_code=204, tags=["platforms"])
async def disconnect_platform(platform: str, user: CurrentUser, session: DBSession) -> None:
    await session.execute(
        delete(PlatformAccount).where(
            PlatformAccount.user_id == user.id, PlatformAccount.platform == platform.lower()
        )
    )
    await session.commit()


@router.get("/platforms/hh/auth-url", tags=["platforms"])
async def hh_auth_url(user: CurrentUser) -> dict:
    try:
        return {"url": build_authorize_url(user.id)}
    except HHOAuthError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


def _oauth_page(title: str, body: str, *, ok: bool, status_code: int = 200) -> HTMLResponse:
    color = "#22c55e" if ok else "#ef4444"
    bot_link = (
        f'<p><a href="https://t.me/{html.escape(settings.bot_username)}">Вернуться в Telegram-бот</a></p>'
        if settings.bot_username
        else ""
    )
    return HTMLResponse(
        f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>{html.escape(title)} — AutoResume</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:#0f172a;color:#e2e8f0;
display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0}}
.box{{max-width:560px;padding:32px;background:#111a2e;border:1px solid #1e293b;border-radius:16px}}
h1{{margin:0 0 12px;font-size:24px;color:{color}}}p{{color:#94a3b8;line-height:1.6}}
a{{color:#60a5fa}}
</style></head><body><div class="box">
<h1>{html.escape(title)}</h1><p>{html.escape(body)}</p>{bot_link}
</div></body></html>""",
        status_code=status_code,
    )


@router.get("/platforms/hh/callback", tags=["platforms"])
async def hh_callback(
    session: DBSession,
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
    error_description: str = Query(default=""),
) -> HTMLResponse:
    """Callback hh OAuth: меняет code на токены и сохраняет аккаунт."""
    if error:
        return _oauth_page(
            "Авторизация hh отменена",
            error_description or error,
            ok=False,
            status_code=400,
        )
    if not code or not state:
        return _oauth_page(
            "Не хватает параметров hh",
            "hh не передал code/state. Попробуйте подключить аккаунт ещё раз.",
            ok=False,
            status_code=400,
        )
    try:
        user_id = decode_state(state)
        user = await session.get(User, user_id)
        if user is None:
            raise HHOAuthError("Пользователь не найден")
        account = await connect_hh_account(session, user, code)
        await session.commit()
    except HHOAuthError as exc:
        await session.rollback()
        return _oauth_page("Не удалось подключить hh.ru", str(exc), ok=False, status_code=400)
    except Exception:
        await session.rollback()
        logger.exception("hh OAuth callback failed")
        return _oauth_page(
            "Ошибка подключения hh.ru",
            "Попробуйте ещё раз или обратитесь в поддержку.",
            ok=False,
            status_code=500,
        )

    resume = (account.meta or {}).get("hh_resume_title")
    details = "Аккаунт hh.ru подключён."
    if resume:
        details += f" Выбранное резюме: {resume}."
    else:
        details += " Резюме на hh.ru не найдено — создайте его и выберите в боте."
    return _oauth_page("hh.ru подключён", details, ok=True)


# --- Резюме --------------------------------------------------------------
async def _ai_with_prompts(session: DBSession) -> AIService:
    ai = AIService()
    prompts = await session.get(AppSetting, "prompts")
    if prompts and prompts.value:
        ai.set_prompts(prompts.value)
    return ai


@router.post("/resumes/generate", response_model=ResumeBundleOut, tags=["resumes"])
async def generate_resume(
    payload: ResumeGenerateIn, user: CurrentUser, session: DBSession
) -> ResumeBundleOut:
    if not user.profile_complete:
        raise HTTPException(
            status_code=400, detail="Заполните профиль: ФИО, желаемая должность и контакт"
        )
    plan = await limits.active_plan(session, user)
    count = payload.count
    if not plan.multi_resume:
        count = 1
    vacancy = None
    vacancy_dict = None
    if payload.vacancy_id:
        vacancy = await session.get(Vacancy, payload.vacancy_id)
        if vacancy is None:
            raise HTTPException(status_code=404, detail="Вакансия не найдена")
        vacancy_dict = vacancy_data(vacancy)

    ai = await _ai_with_prompts(session)
    generated = await ai.generate_resumes(
        user.profile_dict(), vacancy_dict, count=count, style=payload.style
    )
    match = AIService.match_score(user.profile_dict(), vacancy_dict or {})

    saved: list[ResumeOut] = []
    for index, item in enumerate(generated):
        resume = Resume(
            user_id=user.id,
            vacancy_id=vacancy.id if vacancy else None,
            title=item.title,
            content=item.content,
            cover_letter=item.cover_letter,
            version=index + 1,
            platform=vacancy.platform if vacancy else None,
            source=item.source,
        )
        if payload.save:
            session.add(resume)
            await session.flush()
        saved.append(
            ResumeOut(
                id=resume.id if payload.save else None,
                title=resume.title,
                content=resume.content,
                cover_letter=resume.cover_letter,
                source=resume.source,
                version=resume.version,
            )
        )
    await log(session, user.id, "resume_generated", {"count": count, "vacancy_id": payload.vacancy_id})
    await session.commit()
    return ResumeBundleOut(resumes=saved, vacancy=vacancy_dict, match_score=match or None)


@router.get("/resumes", response_model=list[ResumeOut], tags=["resumes"])
async def list_resumes(user: CurrentUser, session: DBSession) -> list[ResumeOut]:
    rows = await session.scalars(
        select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc()).limit(50)
    )
    return [
        ResumeOut(
            id=row.id,
            title=row.title,
            content=row.content,
            cover_letter=row.cover_letter,
            source=row.source,
            version=row.version,
            created_at=row.created_at,
        )
        for row in rows.all()
    ]


@router.delete("/resumes/{resume_id}", status_code=204, tags=["resumes"])
async def delete_resume(resume_id: int, user: CurrentUser, session: DBSession) -> None:
    await session.execute(
        delete(Resume).where(Resume.id == resume_id, Resume.user_id == user.id)
    )
    await session.commit()


# --- Вакансии ------------------------------------------------------------
@router.get("/vacancies", response_model=list[VacancyOut], tags=["vacancies"])
async def vacancies_search(
    user: CurrentUser,
    session: DBSession,
    query: str = Query(default="", max_length=200),
    region: str | None = None,
    salary_min: int | None = Query(default=None, ge=0),
    platform: str | None = None,
    limit: int = Query(default=10, ge=1, le=50),
) -> list[VacancyOut]:
    flt = VacancyFilter(
        text=query or user.desired_position or "",
        region=region or user.city,
        salary_min=salary_min or user.desired_salary,
        limit=limit,
    )
    platforms = [platform] if platform else None
    found = await search_vacancies(session, user, flt, platforms=platforms, limit=limit)
    return [
        VacancyOut(
            id=v.id,
            platform=v.platform,
            external_id=v.external_id,
            title=v.title,
            company=v.company,
            salary=v.salary,
            currency=v.currency,
            url=v.url,
            region=v.region,
            employment=v.employment,
            schedule=v.schedule,
            description=v.description,
        )
        for v in found
    ]


@router.get("/vacancies/{vacancy_id}", response_model=VacancyOut, tags=["vacancies"])
async def vacancy_detail(vacancy_id: int, user: CurrentUser, session: DBSession) -> VacancyOut:
    vacancy = await session.get(Vacancy, vacancy_id)
    if vacancy is None:
        raise HTTPException(status_code=404, detail="Вакансия не найдена")
    return VacancyOut(
        id=vacancy.id,
        platform=vacancy.platform,
        external_id=vacancy.external_id,
        title=vacancy.title,
        company=vacancy.company,
        salary=vacancy.salary,
        currency=vacancy.currency,
        url=vacancy.url,
        region=vacancy.region,
        employment=vacancy.employment,
        schedule=vacancy.schedule,
        description=vacancy.description,
    )


# --- Отклики -------------------------------------------------------------
@router.post("/applications/send", response_model=ApplicationOut, tags=["applications"])
async def submit_application(
    payload: ApplicationSendIn, user: CurrentUser, session: DBSession
) -> ApplicationOut:
    vacancy = await session.get(Vacancy, payload.vacancy_id)
    if vacancy is None:
        raise HTTPException(status_code=404, detail="Вакансия не найдена")
    resume = None
    if payload.resume_id:
        resume = await session.get(Resume, payload.resume_id)
        if resume is None or resume.user_id != user.id:
            raise HTTPException(status_code=404, detail="Резюме не найдено")
    try:
        outcome = await send_application(
            session, user, vacancy, resume=resume, cover_letter=payload.cover_letter
        )
    except LimitExceededError as exc:
        raise HTTPException(
            status_code=429,
            detail=f"Дневной лимит откликов исчерпан ({exc.status.used}/{exc.status.limit})",
        ) from None
    app_row = outcome.application
    return ApplicationOut(
        id=app_row.id,
        status=app_row.status,
        vacancy_id=vacancy.id,
        vacancy_title=vacancy.title,
        company=vacancy.company,
        error=app_row.error,
        auto=app_row.auto,
        sent_at=app_row.sent_at,
        created_at=app_row.created_at,
    )


@router.get("/applications", response_model=list[ApplicationOut], tags=["applications"])
async def applications_list(
    user: CurrentUser, session: DBSession, limit: int = Query(default=20, ge=1, le=100)
) -> list[ApplicationOut]:
    rows = await list_applications(session, user, limit=limit)
    result = []
    for row in rows:
        vacancy = await session.get(Vacancy, row.vacancy_id)
        result.append(
            ApplicationOut(
                id=row.id,
                status=row.status,
                vacancy_id=row.vacancy_id,
                vacancy_title=vacancy.title if vacancy else None,
                company=vacancy.company if vacancy else None,
                error=row.error,
                auto=row.auto,
                sent_at=row.sent_at,
                created_at=row.created_at,
            )
        )
    return result


# --- Лимиты и подписка ---------------------------------------------------
@router.get("/limits", response_model=LimitOut, tags=["subscription"])
async def limits_status(user: CurrentUser, session: DBSession) -> LimitOut:
    plan = await limits.active_plan(session, user)
    status_ = await limits.get_status(session, user)
    return LimitOut(
        limit=status_.limit,
        used=status_.used,
        remaining=status_.remaining,
        exhausted=status_.exhausted,
        plan=plan.code,
    )


@router.get("/subscription", response_model=SubscriptionOut, tags=["subscription"])
async def subscription(user: CurrentUser, session: DBSession) -> SubscriptionOut:
    return SubscriptionOut(**await subscription_info(session, user))


@router.post("/subscription/cancel", response_model=SubscriptionOut, tags=["subscription"])
async def subscription_cancel(user: CurrentUser, session: DBSession) -> SubscriptionOut:
    await cancel_subscription(session, user)
    return SubscriptionOut(**await subscription_info(session, user))


@router.get("/plans", tags=["subscription"])
async def plans_list() -> list[dict]:
    from app.plans import PLAN_ORDER, get_plan as plan_by_code

    return [
        {
            "code": get_plan(code).code,
            "title": get_plan(code).title_ru,
            "price_rub": get_plan(code).price_rub,
            "daily_applications": get_plan(code).daily_applications,
            "features": plan_by_code(code).features_ru,
        }
        for code in PLAN_ORDER
    ]


# --- Автоотправка --------------------------------------------------------
@router.get("/settings/autoapply", response_model=AutoApplyOut, tags=["settings"])
async def read_autoapply(user: CurrentUser) -> AutoApplyOut:
    return AutoApplyOut(
        enabled=user.autoapply_enabled,
        interval_minutes=user.autoapply_interval_minutes,
        filters=user.autoapply_filters or {},
        last_run_at=user.last_autoapply_at,
    )


@router.put("/settings/autoapply", response_model=AutoApplyOut, tags=["settings"])
async def write_autoapply(
    payload: AutoApplyIn, user: CurrentUser, session: DBSession
) -> AutoApplyOut:
    user.autoapply_enabled = payload.enabled
    if payload.interval_minutes:
        user.autoapply_interval_minutes = payload.interval_minutes
    if payload.filters is not None:
        user.autoapply_filters = payload.filters
    await log(session, user.id, "autoapply_updated", {"enabled": payload.enabled})
    await session.commit()
    return AutoApplyOut(
        enabled=user.autoapply_enabled,
        interval_minutes=user.autoapply_interval_minutes,
        filters=user.autoapply_filters or {},
        last_run_at=user.last_autoapply_at,
    )


# --- Аналитика -----------------------------------------------------------
@router.get("/analytics", tags=["analytics"])
async def analytics(user: CurrentUser, session: DBSession) -> dict:
    plan = await limits.active_plan(session, user)
    if not plan.analytics:
        raise HTTPException(status_code=403, detail="Аналитика доступна на тарифе Premium")
    by_status = dict(
        (
            await session.execute(
                select(Application.status, func.count())
                .where(Application.user_id == user.id)
                .group_by(Application.status)
            )
        ).all()
    )
    by_platform = dict(
        (
            await session.execute(
                select(Vacancy.platform, func.count())
                .select_from(Application)
                .join(Vacancy, Vacancy.id == Application.vacancy_id)
                .where(Application.user_id == user.id)
                .group_by(Vacancy.platform)
            )
        ).all()
    )
    total = sum(by_status.values())
    invites = by_status.get("invited", 0)
    return {
        "total_applications": total,
        "by_status": by_status,
        "by_platform": by_platform,
        "response_rate": round((invites + by_status.get("viewed", 0)) / total * 100, 1) if total else 0,
        "conversion_to_invite": round(invites / total * 100, 1) if total else 0,
    }


@router.get("/health", tags=["system"])
async def health(session: DBSession) -> dict:
    await session.execute(select(func.count()).select_from(User))
    return {
        "status": "ok",
        "time": datetime.now(timezone.utc).isoformat(),
        "ai_llm": AIService().llm_enabled,
        "bot_configured": bool(settings.bot_token),
    }


