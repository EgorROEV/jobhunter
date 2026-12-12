"""Подписки и платежи (разделы 5.7, 17 ТЗ)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Payment, Subscription, User
from app.plans import Plan, get_plan
from app.services import limits
from app.services.users import log


async def get_subscription(session: AsyncSession, user: User) -> Subscription | None:
    return await session.scalar(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(Subscription.created_at.desc())
    )


async def subscription_info(session: AsyncSession, user: User) -> dict:
    plan = await limits.active_plan(session, user)
    subscription = await get_subscription(session, user)
    status = await limits.get_status(session, user)
    expires_at = subscription.expires_at if subscription and subscription.is_active else None
    return {
        "plan": plan.code,
        "title": plan.title_ru,
        "price_rub": plan.price_rub,
        "daily_limit": plan.daily_applications,
        "used_today": status.used,
        "remaining_today": status.remaining,
        "ai_chat": plan.ai_chat,
        "analytics": plan.analytics,
        "multi_resume": plan.multi_resume,
        "status": subscription.status if subscription else "none",
        "expires_at": expires_at.isoformat() if expires_at else None,
    }


def generate_external_id(prefix: str = "pay") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:16]}"


async def create_payment(
    session: AsyncSession,
    user: User,
    plan: Plan,
    *,
    provider: str,
    external_id: str | None = None,
    status: str = "pending",
    payload: dict | None = None,
) -> Payment:
    payment = Payment(
        user_id=user.id,
        amount=plan.price_rub,
        provider=provider,
        external_id=external_id or generate_external_id(provider),
        plan=plan.code,
        status=status,
        payload=payload or {},
    )
    session.add(payment)
    await session.flush()
    await session.commit()
    return payment


async def activate_subscription(
    session: AsyncSession,
    user: User,
    plan_code: str,
    *,
    months: int = 1,
) -> Subscription:
    plan = get_plan(plan_code)
    if plan.code == "free":
        raise ValueError("free plan cannot be activated")
    subscription = await get_subscription(session, user)
    now = datetime.now(timezone.utc)
    if subscription and subscription.is_active:
        subscription.plan = plan.code
        base = subscription.expires_at or now
        if base.tzinfo is None:
            base = base.replace(tzinfo=timezone.utc)
        subscription.expires_at = base + timedelta(days=30 * months)
        subscription.status = "active"
    else:
        subscription = Subscription(
            user_id=user.id,
            plan=plan.code,
            status="active",
            started_at=now,
            expires_at=now + timedelta(days=30 * months),
            auto_renew=True,
        )
        session.add(subscription)
    await session.flush()
    await log(session, user.id, "subscription_activated", {"plan": plan.code, "months": months})
    await session.commit()
    return subscription


async def cancel_subscription(session: AsyncSession, user: User) -> Subscription | None:
    subscription = await get_subscription(session, user)
    if subscription:
        subscription.auto_renew = False
        subscription.status = "canceled"
        await log(session, user.id, "subscription_canceled", {"plan": subscription.plan})
        await session.commit()
    return subscription


async def confirm_payment(
    session: AsyncSession, payment: Payment, *, external_id: str | None = None
) -> Payment:
    """Идемпотентно подтверждает платёж и активирует подписку."""
    if payment.status == "succeeded":
        return payment
    payment.status = "succeeded"
    if external_id:
        payment.external_id = external_id
    await session.flush()
    user = await session.get(User, payment.user_id)
    if user is not None:
        await activate_subscription(session, user, payment.plan)
    await log(session, payment.user_id, "payment_succeeded", {"payment_id": payment.id})
    await session.commit()
    return payment


async def mark_failed(session: AsyncSession, payment: Payment, reason: str | None = None) -> Payment:
    payment.status = "failed"
    payment.payload = {**(payment.payload or {}), "reason": reason}
    await session.commit()
    return payment
