"""Дневные лимиты откликов по тарифам (разделы 8, 17.2 ТЗ)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import AppSetting, DailyLimit, Subscription, User
from app.plans import Plan, get_plan


@dataclass
class LimitStatus:
    limit: int
    used: int

    @property
    def remaining(self) -> int:
        return max(self.limit - self.used, 0)

    @property
    def exhausted(self) -> bool:
        return self.used >= self.limit

    @property
    def usage_ratio(self) -> float:
        if self.limit <= 0:
            return 1.0
        return min(self.used / self.limit, 1.0)

    @property
    def near_limit(self) -> bool:
        return self.usage_ratio >= settings.limit_warning_threshold


def today() -> date:
    return datetime.now(timezone.utc).date()


async def active_plan(session: AsyncSession, user: User) -> Plan:
    subscription = await session.scalar(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(Subscription.created_at.desc())
    )
    if subscription and subscription.is_active:
        plan = get_plan(subscription.plan)
        override = await _limit_override(session, plan.code)
        if override is not None:
            return _with_limit(plan, override)
        return plan
    free = get_plan("free")
    override = await _limit_override(session, free.code)
    return _with_limit(free, override) if override is not None else free


def _with_limit(plan: Plan, limit: int) -> Plan:
    from dataclasses import replace

    return replace(plan, daily_applications=limit)


async def _limit_override(session: AsyncSession, plan_code: str) -> int | None:
    setting = await session.get(AppSetting, "plan_limits")
    if not setting or not setting.value:
        return None
    value = setting.value.get(plan_code)
    return int(value) if value is not None else None


async def _row(session: AsyncSession, user_id: int, day: date) -> DailyLimit:
    row = await session.scalar(
        select(DailyLimit).where(DailyLimit.user_id == user_id, DailyLimit.date == day)
    )
    if row:
        return row
    row = DailyLimit(user_id=user_id, date=day, applications_count=0)
    session.add(row)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        row = await session.scalar(
            select(DailyLimit).where(DailyLimit.user_id == user_id, DailyLimit.date == day)
        )
        assert row is not None
    return row


async def get_status(session: AsyncSession, user: User, day: date | None = None) -> LimitStatus:
    day = day or today()
    plan = await active_plan(session, user)
    row = await _row(session, user.id, day)
    return LimitStatus(limit=plan.daily_applications, used=row.applications_count)


async def try_consume(session: AsyncSession, user: User, day: date | None = None) -> bool:
    """Атомарно увеличивает счётчик, если лимит не исчерпан.

    Возвращает False, если отправка не разрешена.
    """
    day = day or today()
    status = await get_status(session, user, day)
    if status.exhausted:
        return False
    result = await session.execute(
        update(DailyLimit)
        .where(
            DailyLimit.user_id == user.id,
            DailyLimit.date == day,
            DailyLimit.applications_count < status.limit,
        )
        .values(applications_count=DailyLimit.applications_count + 1)
    )
    if result.rowcount == 0:
        return False
    await session.commit()
    return True


async def reset_counter(session: AsyncSession, user_id: int, day: date | None = None) -> None:
    day = day or today()
    await session.execute(
        update(DailyLimit)
        .where(DailyLimit.user_id == user_id, DailyLimit.date == day)
        .values(applications_count=0)
    )
    await session.commit()
