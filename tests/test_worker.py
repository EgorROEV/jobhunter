"""Воркер автоотправки: интервалы, лимиты, повторные запуски."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from app.db import get_session_factory
from app.models import Application, Subscription, User
from app.services import limits
from app.services.worker import AutoApplyWorker, is_due, with_jitter


def _user_kwargs(**overrides):
    now = datetime.now(timezone.utc)
    base = dict(
        full_name="Авто Пользователь",
        desired_position="Python-разработчик",
        email="auto@example.com",
        skills="Python, FastAPI",
        consent_at=now,
        autoapply_enabled=True,
        autoapply_interval_minutes=60,
        locale="ru",
    )
    base.update(overrides)
    return base


async def _add_user(session, telegram_id: int, **overrides) -> User:
    user = User(telegram_id=telegram_id, **_user_kwargs(**overrides))
    session.add(user)
    await session.commit()
    return user


def test_jitter_stays_within_bounds():
    rng = random.Random(7)
    for _ in range(50):
        delta = with_jitter(60, rng)
        assert timedelta(minutes=48) <= delta <= timedelta(minutes=72)


def test_is_due_rules():
    now = datetime.now(timezone.utc)
    user = User(telegram_id=1, **_user_kwargs())
    user.autoapply_filters = {}
    assert is_due(user, now) is True

    user.autoapply_enabled = False
    assert is_due(user, now) is False
    user.autoapply_enabled = True

    user.last_autoapply_at = now - timedelta(minutes=10)
    assert is_due(user, now) is False
    user.last_autoapply_at = now - timedelta(minutes=120)
    assert is_due(user, now) is True

    user.consent_at = None
    assert is_due(user, now) is False


async def test_worker_sends_applications_and_marks_timestamp(session):
    user = await _add_user(session, 9001, autoapply_filters={"text": "python"})
    worker = AutoApplyWorker(
        get_session_factory(), max_per_tick=2, send_delay=0, rng=random.Random(1)
    )
    now = datetime.now(timezone.utc)
    report = await worker.run_once(now=now)
    assert report.checked == 1
    assert report.sent == 2
    assert report.details

    await session.refresh(user)
    assert user.last_autoapply_at is not None
    count = (await session.execute(Application.__table__.select())).all()
    assert len(count) == 2
    assert all(row.auto is True for row in count)

    # Повторный запуск сразу же: интервал не вышел — пропуск.
    second = await worker.run_once(now=now)
    assert second.skipped == 1
    assert second.sent == 0


async def test_worker_respects_daily_limit(session):
    user = await _add_user(session, 9002)
    for _ in range(3):
        await limits.try_consume(session, user)
    worker = AutoApplyWorker(get_session_factory(), max_per_tick=5, send_delay=0)
    report = await worker.run_once(now=datetime.now(timezone.utc))
    assert report.sent == 2  # осталось 2 из 5
    status = await limits.get_status(session, user)
    assert status.used == 5
    assert status.exhausted


async def test_worker_skips_incomplete_profiles_and_disabled_users(session):
    await _add_user(session, 9003, autoapply_enabled=False)
    await _add_user(session, 9004, full_name=None, email=None, desired_position=None)
    worker = AutoApplyWorker(get_session_factory(), max_per_tick=1, send_delay=0)
    report = await worker.run_once(now=datetime.now(timezone.utc))
    assert report.sent == 0
    assert report.checked == 1  # выключенные пользователи не попадают в выборку
    assert report.skipped == 1  # незаполненный профиль пропускается


async def test_worker_handles_pro_plan(session):
    user = await _add_user(session, 9005)
    session.add(
        Subscription(
            user_id=user.id,
            plan="pro",
            status="active",
            expires_at=datetime.now(timezone.utc) + timedelta(days=5),
        )
    )
    await session.commit()
    worker = AutoApplyWorker(get_session_factory(), max_per_tick=4, send_delay=0)
    report = await worker.run_once(now=datetime.now(timezone.utc))
    assert report.sent == 4
    status = await limits.get_status(session, user)
    assert status.limit == 50
    assert status.used == 4
