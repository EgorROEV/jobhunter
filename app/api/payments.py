"""Платежи: создание платежа и вебхук провайдера (раздел 5.7 ТЗ)."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid

import httpx
from fastapi import APIRouter, Header, HTTPException, Request, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DBSession
from app.api.schemas import PaymentCreateIn
from app.config import settings
from app.models import Payment, User
from app.plans import get_plan
from app.services.subscriptions import confirm_payment, create_payment, mark_failed
from app.services.users import log

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


def sign_payload(body: bytes, secret: str | None = None) -> str:
    secret = secret if secret is not None else settings.payment_webhook_secret
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@router.post("/payments/create", tags=["payments"])
async def create_payment_endpoint(
    payload: PaymentCreateIn, user: CurrentUser, session: DBSession
) -> dict:
    plan = get_plan(payload.plan)
    if not plan.is_paid:
        raise HTTPException(status_code=400, detail="Бесплатный тариф не требует оплаты")
    provider = payload.provider.lower()

    if provider == "telegram":
        if not settings.telegram_payment_token:
            raise HTTPException(status_code=503, detail="Telegram Payments не настроен")
        payment = await create_payment(session, user, plan, provider="telegram")
        return {
            "payment_id": payment.id,
            "external_id": payment.external_id,
            "invoice": {
                "title": f"AutoResume {plan.title_ru}",
                "description": plan.features_ru,
                "payload": str(payment.id),
                "currency": settings.currency,
                "prices": [{"label": plan.title_ru, "amount": plan.price_rub * 100}],
            },
        }

    if provider == "yookassa":
        if not (settings.yookassa_shop_id and settings.yookassa_secret_key):
            raise HTTPException(status_code=503, detail="ЮKassa не настроена")
        payment = await create_payment(session, user, plan, provider="yookassa")
        idempotence_key = str(uuid.uuid4())
        body = {
            "amount": {"value": f"{plan.price_rub:.2f}", "currency": settings.currency},
            "capture": True,
            "confirmation": {
                "type": "redirect",
                "return_url": f"{settings.public_base_url}/payment/success",
            },
            "description": f"AutoResume {plan.title_ru} (30 дней)",
            "metadata": {"payment_id": payment.id, "user_id": user.id},
        }
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                response = await client.post(
                    "https://api.yookassa.ru/v3/payments",
                    json=body,
                    auth=(settings.yookassa_shop_id, settings.yookassa_secret_key),
                    headers={"Idempotence-Key": idempotence_key},
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            await mark_failed(session, payment, str(exc))
            raise HTTPException(status_code=502, detail=f"ЮKassa недоступна: {exc}") from None
        payment.external_id = data.get("id")
        payment.payload = {"confirmation_url": (data.get("confirmation") or {}).get("confirmation_url")}
        await session.commit()
        return {
            "payment_id": payment.id,
            "external_id": payment.external_id,
            "confirmation_url": (data.get("confirmation") or {}).get("confirmation_url"),
        }

    if provider == "manual":
        # Тестовый провайдер: платёж создаётся в статусе pending, подтверждается вебхуком.
        payment = await create_payment(session, user, plan, provider="manual")
        return {"payment_id": payment.id, "external_id": payment.external_id, "status": "pending"}

    raise HTTPException(status_code=400, detail=f"Неизвестный провайдер: {provider}")


@router.post("/webhooks/payment", tags=["payments"])
async def payment_webhook(
    request: Request,
    session: DBSession,
    x_signature: str | None = Header(default=None),
) -> dict:
    raw = await request.body()
    if not x_signature or not hmac.compare_digest(sign_payload(raw), x_signature):
        raise HTTPException(status_code=401, detail="Неверная подпись вебхука")
    try:
        data = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Некорректный JSON") from None

    event = str(data.get("event") or data.get("type") or "payment.succeeded")
    external_id = data.get("payment_id") or data.get("external_id") or data.get("object_id")
    payment: Payment | None = None
    if external_id:
        payment = await session.scalar(select(Payment).where(Payment.external_id == str(external_id)))
    if payment is None and data.get("payment_row_id"):
        payment = await session.get(Payment, int(data["payment_row_id"]))
    if payment is None:
        raise HTTPException(status_code=404, detail="Платёж не найден")

    if event.endswith("canceled") or event.endswith("failed"):
        await mark_failed(session, payment, data.get("reason"))
        return {"status": "failed"}

    await confirm_payment(session, payment, external_id=str(external_id) if external_id else None)
    logger.info("payment %s confirmed via webhook", payment.id)
    user = await session.get(User, payment.user_id)
    if user:
        await log(session, user.id, "webhook_payment_confirmed", {"payment_id": payment.id})
        await session.commit()
    return {"status": "ok", "payment_id": payment.id}


@router.get("/payments", tags=["payments"])
async def my_payments(user: CurrentUser, session: DBSession) -> list[dict]:
    rows = await session.scalars(
        select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc()).limit(50)
    )
    return [
        {
            "id": row.id,
            "plan": row.plan,
            "amount": row.amount,
            "currency": row.currency,
            "provider": row.provider,
            "external_id": row.external_id,
            "status": row.status,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows.all()
    ]

