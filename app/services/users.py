"""Пользователи: создание, согласие на обработку данных, права доступа."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LogEntry, User


async def get_by_telegram_id(session: AsyncSession, telegram_id: int) -> User | None:
    return await session.scalar(select(User).where(User.telegram_id == telegram_id))


async def get_or_create(
    session: AsyncSession,
    telegram_id: int,
    *,
    username: str | None = None,
    full_name: str | None = None,
    locale: str = "ru",
) -> User:
    user = await get_by_telegram_id(session, telegram_id)
    if user is None:
        user = User(telegram_id=telegram_id, username=username, locale=locale)
        if full_name:
            user.full_name = full_name
        session.add(user)
        await session.flush()
        await log(session, user.id, "user_created", {"telegram_id": telegram_id})
    else:
        if username and user.username != username:
            user.username = username
        if full_name and not user.full_name:
            user.full_name = full_name
    await session.commit()
    return user


def give_consent(user: User) -> None:
    user.consent_at = datetime.now(timezone.utc)


def has_consent(user: User) -> bool:
    return user.consent_at is not None


def is_admin(user: User) -> bool:
    return user.role == "admin"


async def log(session: AsyncSession, user_id: int | None, action: str, meta: dict | None = None) -> None:
    session.add(LogEntry(user_id=user_id, action=action, metadata_json=meta or {}))
    await session.flush()


PROFILE_FIELDS = (
    "full_name",
    "email",
    "phone",
    "city",
    "desired_position",
    "desired_salary",
    "experience",
    "education",
    "skills",
    "languages",
    "portfolio",
)


def update_profile(user: User, data: dict) -> User:
    for field_name in PROFILE_FIELDS:
        if field_name not in data:
            continue
        value = data[field_name]
        if field_name == "desired_salary":
            user.desired_salary = int(value) if value not in (None, "", 0) else None
        elif value is None:
            setattr(user, field_name, None)
        else:
            setattr(user, field_name, str(value).strip())
    return user
