"""Платежи, вебхук и админ-панель."""
from __future__ import annotations

import json

import pyotp
import pytest

from app.api.payments import sign_payload
from app.config import settings


async def _auth(client, telegram_id: int = 31337) -> dict:
    response = await client.post("/api/auth/telegram", json={"telegram_id": telegram_id})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_manual_payment_and_signed_webhook_activate_plan(client):
    headers = await _auth(client)
    created = await client.post(
        "/api/payments/create", json={"plan": "pro", "provider": "manual"}, headers=headers
    )
    assert created.status_code == 200, created.text
    payment = created.json()
    assert payment["status"] == "pending"

    body = json.dumps({"event": "payment.succeeded", "payment_id": payment["external_id"]}).encode()
    response = await client.post(
        "/api/webhooks/payment",
        content=body,
        headers={"X-Signature": sign_payload(body), "Content-Type": "application/json"},
    )
    assert response.status_code == 200, response.text

    info = (await client.get("/api/subscription", headers=headers)).json()
    assert info["plan"] == "pro"
    assert info["daily_limit"] == 50
    assert info["expires_at"]

    # Идемпотентность: повторный вебхук не продлевает подписку второй раз.
    repeat = await client.post(
        "/api/webhooks/payment",
        content=body,
        headers={"X-Signature": sign_payload(body), "Content-Type": "application/json"},
    )
    assert repeat.status_code == 200
    again = (await client.get("/api/subscription", headers=headers)).json()
    assert again["expires_at"] == info["expires_at"]


async def test_webhook_rejects_bad_signature(client):
    body = json.dumps({"event": "payment.succeeded", "payment_id": "x"}).encode()
    response = await client.post(
        "/api/webhooks/payment",
        content=body,
        headers={"X-Signature": "deadbeef", "Content-Type": "application/json"},
    )
    assert response.status_code == 401

    response = await client.post(
        "/api/webhooks/payment", content=body, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 401


async def test_webhook_unknown_payment_returns_404(client):
    body = json.dumps({"event": "payment.succeeded", "payment_id": "nope"}).encode()
    response = await client.post(
        "/api/webhooks/payment",
        content=body,
        headers={"X-Signature": sign_payload(body), "Content-Type": "application/json"},
    )
    assert response.status_code == 404


async def test_failed_payment_webhook_marks_payment(client):
    headers = await _auth(client, 31338)
    payment = (
        await client.post(
            "/api/payments/create", json={"plan": "premium", "provider": "manual"}, headers=headers
        )
    ).json()
    body = json.dumps({"event": "payment.canceled", "payment_id": payment["external_id"]}).encode()
    response = await client.post(
        "/api/webhooks/payment",
        content=body,
        headers={"X-Signature": sign_payload(body), "Content-Type": "application/json"},
    )
    assert response.status_code == 200
    info = (await client.get("/api/subscription", headers=headers)).json()
    assert info["plan"] == "free"


async def test_telegram_provider_without_token_is_unavailable(client):
    headers = await _auth(client, 31339)
    response = await client.post(
        "/api/payments/create", json={"plan": "pro", "provider": "telegram"}, headers=headers
    )
    assert response.status_code == 503


async def test_free_plan_cannot_be_purchased(client):
    headers = await _auth(client, 31340)
    response = await client.post(
        "/api/payments/create", json={"plan": "free", "provider": "manual"}, headers=headers
    )
    assert response.status_code == 400


async def test_cancel_subscription(client):
    headers = await _auth(client, 31341)
    await client.post(
        "/api/payments/create", json={"plan": "pro", "provider": "manual"}, headers=headers
    )
    payment = (await client.get("/api/payments", headers=headers)).json()[0]
    body = json.dumps({"event": "payment.succeeded", "payment_id": payment["external_id"]}).encode()
    await client.post(
        "/api/webhooks/payment",
        content=body,
        headers={"X-Signature": sign_payload(body), "Content-Type": "application/json"},
    )
    canceled = await client.post("/api/subscription/cancel", headers=headers)
    assert canceled.status_code == 200
    assert canceled.json()["plan"] == "free"


# --- Админ-панель --------------------------------------------------------
async def test_admin_dashboard_requires_login(client):
    response = await client.get("/admin/dashboard")
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/admin/login"


async def test_admin_login_wrong_password(client):
    response = await client.post(
        "/admin/login", data={"login": "admin", "password": "wrong", "code": ""}
    )
    assert response.status_code == 401
    assert "Неверный логин" in response.text


async def test_admin_login_and_pages(client):
    login = await client.post(
        "/admin/login", data={"login": "admin", "password": "admin-test-password", "code": ""}
    )
    assert login.status_code in (302, 303)
    assert client.cookies.get("autoresume_admin")

    dashboard = await client.get("/admin/dashboard")
    assert dashboard.status_code == 200
    assert "Дашборд" in dashboard.text

    # создаём пользователя через API, чтобы он появился в админке
    await _auth(client, 555000)
    users = await client.get("/admin/users", params={"q": "555000"})
    assert users.status_code == 200
    assert "555000" in users.text

    payments = await client.get("/admin/payments")
    assert payments.status_code == 200
    logs = await client.get("/admin/logs")
    assert logs.status_code == 200
    assert "user_created" in logs.text


async def test_admin_navigation_links_all_resolve(client):
    import re

    await client.post(
        "/admin/login", data={"login": "admin", "password": "admin-test-password", "code": ""}
    )
    dashboard = await client.get("/admin/dashboard")
    assert dashboard.status_code == 200

    links = set(re.findall(r'href="(/admin[^"]*)"', dashboard.text))
    expected = {
        "/admin/dashboard",
        "/admin/users",
        "/admin/payments",
        "/admin/logs",
        "/admin/settings",
        "/admin/logout",
    }
    assert expected <= links, expected - links

    for link in sorted(links - {"/admin/logout"}):
        response = await client.get(link)
        assert response.status_code == 200, (link, response.status_code)
        assert "<main>" in response.text

    logout = await client.get("/admin/logout", follow_redirects=False)
    assert logout.status_code == 303
    assert logout.headers["location"] == "/admin/login"

    root = await client.get("/admin", follow_redirects=False)
    assert root.status_code in (302, 307)
    assert root.headers["location"] == "/admin/dashboard"


async def test_admin_settings_save_prompts_and_limits(client):
    await client.post(
        "/admin/login", data={"login": "admin", "password": "admin-test-password", "code": ""}
    )
    response = await client.post(
        "/admin/settings",
        data={
            "limit_free": "7",
            "prompt_resume": "Кастомный промпт резюме",
            "prompt_cover_letter": "Кастомное письмо",
            "prompt_chat": "Кастомный чат",
        },
    )
    assert response.status_code == 200
    assert "Сохранено" in response.text

    page = await client.get("/admin/settings")
    assert "Кастомный промпт резюме" in page.text

    # Лимит free из админки применяется к API
    headers = await _auth(client, 555001)
    limits_info = (await client.get("/api/limits", headers=headers)).json()
    assert limits_info["limit"] == 7


async def test_admin_2fa_is_enforced(client, monkeypatch):
    secret = pyotp.random_base32()
    monkeypatch.setattr(settings, "admin_totp_secret", secret)
    missing = await client.post(
        "/admin/login", data={"login": "admin", "password": "admin-test-password", "code": ""}
    )
    assert missing.status_code == 401
    assert "двухфактор" in missing.text.lower()

    code = pyotp.TOTP(secret).now()
    ok = await client.post(
        "/admin/login",
        data={"login": "admin", "password": "admin-test-password", "code": code},
    )
    assert ok.status_code in (302, 303)
    monkeypatch.setattr(settings, "admin_totp_secret", None)


@pytest.mark.parametrize("event", ["payment.succeeded", "invoice.paid"])
async def test_webhook_accepts_provider_events(client, event):
    headers = await _auth(client, 555002)
    payment = (
        await client.post(
            "/api/payments/create", json={"plan": "pro", "provider": "manual"}, headers=headers
        )
    ).json()
    body = json.dumps({"event": event, "payment_id": payment["external_id"]}).encode()
    response = await client.post(
        "/api/webhooks/payment",
        content=body,
        headers={"X-Signature": sign_payload(body), "Content-Type": "application/json"},
    )
    assert response.status_code == 200
