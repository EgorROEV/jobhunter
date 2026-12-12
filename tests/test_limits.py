"""Лимиты откликов и подписки."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models import AppSetting, DailyLimit, Subscription, User
from app.plans import get_plan
from app.services import limits


async def _make_user(session, telegram_id: int = 1, **kwargs) -> User:
    user = User(
        telegram_id=telegram_id,
        full_name="Иван Петров",
        desired_position="Python-разработчик",
        email="ivan@example.com",
        skills="Python, FastAPI, PostgreSQL",
        **kwargs,
    )
    session.add(user)
    await session.commit()
    return user


async def test_free_plan_allows_five_applications(session):
    user = await _make_user(session)
    status = await limits.get_status(session, user)
    assert status.limit == 5
    assert status.used == 0

    for expected in range(1, 6):
        assert await limits.try_consume(session, user) is True
        status = await limits.get_status(session, user)
        assert status.used == expected

    assert status.exhausted is True
    assert await limits.try_consume(session, user) is False


async def test_active_subscription_raises_limit(session):
    user = await _make_user(session, telegram_id=2)
    session.add(
        Subscription(
            user_id=user.id,
            plan="pro",
            status="active",
            expires_at=datetime.now(timezone.utc) + timedelta(days=10),
        )
    )
    await session.commit()
    plan = await limits.active_plan(session, user)
    assert plan.code == "pro"
    assert plan.daily_applications == 50

    status = await limits.get_status(session, user)
    assert status.limit == 50


async def test_expired_subscription_falls_back_to_free(session):
    user = await _make_user(session, telegram_id=3)
    session.add(
        Subscription(
            user_id=user.id,
            plan="premium",
            status="active",
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
    )
    await session.commit()
    plan = await limits.active_plan(session, user)
    assert plan.code == "free"
    assert plan.daily_applications == get_plan("free").daily_applications


async def test_admin_limit_override_is_applied(session):
    user = await _make_user(session, telegram_id=4)
    session.add(AppSetting(key="plan_limits", value={"free": 2}))
    await session.commit()
    status = await limits.get_status(session, user)
    assert status.limit == 2
    assert await limits.try_consume(session, user) is True
    assert await limits.try_consume(session, user) is True
    assert await limits.try_consume(session, user) is False


async def test_counters_are_per_day(session):
    user = await _make_user(session, telegram_id=5)
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).date()
    await limits.try_consume(session, user, day=yesterday)
    today_status = await limits.get_status(session, user)
    assert today_status.used == 0
    rows = (await session.execute(DailyLimit.__table__.select())).all()
    assert len(rows) == 2


async def test_near_limit_flag(session):
    user = await _make_user(session, telegram_id=6)
    for _ in range(4):
        await limits.try_consume(session, user)
    status = await limits.get_status(session, user)
    assert status.near_limit is True
    assert status.remaining == 1
