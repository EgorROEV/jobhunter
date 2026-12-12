"""Воркер автоотправки откликов (разделы 5.5, 8 ТЗ).

Работает как asyncio-задача внутри API-процесса: для каждого пользователя с
включённой автоотправкой раз в N минут (с рандомизацией интервала) ищет новые
вакансии и отправляет отклики в пределах дневного лимита.
"""
from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings, settings as default_settings
from app.db import get_session_factory
from app.models import Application, User
from app.services import limits, notifications
from app.services.applications import LimitExceededError, search_vacancies, send_application
from app.services.platforms.base import VacancyFilter

logger = logging.getLogger(__name__)


@dataclass
class WorkerReport:
    checked: int = 0
    sent: int = 0
    manual: int = 0
    failed: int = 0
    skipped: int = 0
    details: list[dict] = field(default_factory=list)


def with_jitter(minutes: int, rng: random.Random | None = None) -> timedelta:
    """Интервал с рандомизацией ±20%, чтобы отклики не выглядели роботом."""
    rng = rng or random
    factor = rng.uniform(0.8, 1.2)
    return timedelta(minutes=max(5, minutes * factor))


def is_due(user: User, now: datetime, rng: random.Random | None = None) -> bool:
    if not user.autoapply_enabled or user.is_blocked or not user.profile_complete:
        return False
    if user.consent_at is None:
        return False
    if user.last_autoapply_at is None:
        return True
    last = user.last_autoapply_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    rng = rng or random
    interval = with_jitter(user.autoapply_interval_minutes or 60, rng)
    return now - last >= interval


class AutoApplyWorker:
    def __init__(
        self,
        settings: Settings | None = None,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        *,
        max_per_tick: int = 3,
        send_delay: float = 2.0,
        rng: random.Random | None = None,
    ):
        self.settings = settings or default_settings
        self._session_factory = session_factory
        self.max_per_tick = max_per_tick
        self.send_delay = send_delay
        self.rng = rng or random.Random()
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        return self._session_factory or get_session_factory()

    async def run_once(self, now: datetime | None = None) -> WorkerReport:
        now = now or datetime.now(timezone.utc)
        report = WorkerReport()
        async with self.session_factory() as session:
            users = (
                await session.scalars(
                    select(User).where(User.autoapply_enabled.is_(True), User.is_blocked.is_(False))
                )
            ).all()
            for user in users:
                report.checked += 1
                if not is_due(user, now, self.rng):
                    report.skipped += 1
                    continue
                try:
                    await self._process_user(session, user, now, report)
                except Exception as exc:  # noqa: BLE001 - один пользователь не ломает цикл
                    logger.exception("autoapply for user %s failed", user.id)
                    report.failed += 1
                    report.details.append({"user_id": user.id, "error": str(exc)})
                    await session.rollback()
        return report

    async def _process_user(
        self, session: AsyncSession, user: User, now: datetime, report: WorkerReport
    ) -> None:
        status = await limits.get_status(session, user)
        if status.remaining <= 0:
            user.last_autoapply_at = now
            await session.commit()
            report.skipped += 1
            report.details.append({"user_id": user.id, "reason": "limit"})
            return

        filters = dict(user.autoapply_filters or {})
        flt = VacancyFilter.from_dict(
            {
                "text": filters.get("text") or user.desired_position or "",
                "region": filters.get("region") or user.city,
                "salary_min": filters.get("salary_min") or user.desired_salary,
                "exclude_companies": filters.get("exclude_companies") or [],
                "limit": max(self.max_per_tick * 3, 5),
            }
        )
        vacancies = await search_vacancies(session, user, flt, limit=flt.limit)
        applied_ids = set(
            (
                await session.scalars(
                    select(Application.vacancy_id).where(Application.user_id == user.id)
                )
            ).all()
        )
        candidates = [v for v in vacancies if v.id not in applied_ids][: self.max_per_tick]

        sent_here = 0
        manual_here = 0
        for vacancy in candidates:
            if sent_here >= status.remaining:
                break
            try:
                outcome = await send_application(session, user, vacancy, auto=True)
            except LimitExceededError:
                break
            if outcome.status == "sent":
                report.sent += 1
                sent_here += 1
            elif outcome.status == "manual":
                report.manual += 1
                manual_here += 1
            elif outcome.status == "failed":
                report.failed += 1
            report.details.append(
                {
                    "user_id": user.id,
                    "vacancy_id": vacancy.id,
                    "status": outcome.status,
                    "title": vacancy.title,
                }
            )
            if self.send_delay:
                await asyncio.sleep(self.send_delay * self.rng.uniform(0.5, 1.5))

        user.last_autoapply_at = now
        await session.commit()

        if sent_here or manual_here:
            after = await limits.get_status(session, user)
            await notifications.notify(
                user.telegram_id,
                f"Автоотправка: {sent_here} новых откликов. "
                f"Осталось сегодня: {after.remaining} из {after.limit}.",
            )

    # --- управление фоновой задачей ---------------------------------
    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._loop())
        logger.info("autoapply worker started")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._task = None
        logger.info("autoapply worker stopped")

    async def _loop(self) -> None:
        tick = max(5, self.settings.worker_tick_seconds)
        while not self._stop.is_set():
            try:
                report = await self.run_once()
                if report.sent or report.manual or report.failed:
                    logger.info(
                        "worker tick: checked=%s sent=%s manual=%s failed=%s",
                        report.checked,
                        report.sent,
                        report.manual,
                        report.failed,
                    )
            except Exception:  # noqa: BLE001 - цикл не должен умирать
                logger.exception("worker tick failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=tick)
            except asyncio.TimeoutError:
                continue
