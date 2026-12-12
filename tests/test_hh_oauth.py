"""Тесты авторизации hh.ru: ссылка, state, обмен кода, refresh и callback."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.api import routes
from app.config import settings
from app.crypto import decrypt, encrypt
from app.models import PlatformAccount, User
from app.security import create_access_token
from app.services.platforms.hh_oauth import (
    HHOAuthError,
    build_authorize_url,
    connect_hh_account,
    decode_state,
    ensure_access_token,
    pick_resume,
    select_hh_resume,
)


def _hh_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "hh_client_id", "client-id")
    monkeypatch.setattr(settings, "hh_client_secret", "client-secret")
    monkeypatch.setattr(settings, "hh_redirect_uri", "https://example.test/hh/callback")


async def _make_user(session, telegram_id: int = 700700) -> User:
    user = User(telegram_id=telegram_id, full_name="Тест hh")
    session.add(user)
    await session.flush()
    return user


def _hh_client(routes_map: dict[tuple[str, str], httpx.Response]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        key = (request.method, request.url.path)
        if key not in routes_map:
            return httpx.Response(404, json={"errors": [{"value": f"no route {key}"}]})
        return routes_map[key]

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_authorize_url_requires_configured_app(monkeypatch):
    monkeypatch.setattr(settings, "hh_client_id", "")
    monkeypatch.setattr(settings, "hh_client_secret", "")
    with pytest.raises(HHOAuthError):
        build_authorize_url(42)


def test_authorize_url_contains_client_and_signed_state(monkeypatch):
    _hh_settings(monkeypatch)
    url = build_authorize_url(42)
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    assert parsed.netloc == "hh.ru"
    assert query["response_type"] == ["code"]
    assert query["client_id"] == ["client-id"]
    assert query["redirect_uri"] == ["https://example.test/hh/callback"]
    assert decode_state(query["state"][0]) == 42


def test_decode_state_rejects_foreign_and_broken_tokens():
    with pytest.raises(HHOAuthError):
        decode_state("not-a-token")
    with pytest.raises(HHOAuthError):
        decode_state(create_access_token(42))
    with pytest.raises(HHOAuthError):
        decode_state(create_access_token("abc", role="hh_oauth"))


def test_pick_resume_prefers_published():
    resumes = [
        {"id": "1", "title": "Черновик", "status": {"id": "not_published"}},
        {"id": "2", "title": "Опубликовано", "status": {"id": "published"}},
    ]
    assert pick_resume(resumes)["id"] == "2"
    assert pick_resume([]) is None


async def test_connect_hh_account_stores_encrypted_tokens_and_resume(
    session, monkeypatch
):
    _hh_settings(monkeypatch)
    user = await _make_user(session)
    routes_map = {
        ("POST", "/token"): httpx.Response(
            200,
            json={
                "access_token": "access-1",
                "refresh_token": "refresh-1",
                "expires_in": 3600,
            },
        ),
        ("GET", "/me"): httpx.Response(200, json={"id": "77", "email": "user@example.com"}),
        ("GET", "/resumes/mine"): httpx.Response(
            200,
            json={
                "items": [
                    {"id": "r-draft", "title": "Черновик", "status": {"id": "not_published"}},
                    {"id": "r-main", "title": "Python-разработчик", "status": {"id": "published"}},
                ]
            },
        ),
    }
    async with _hh_client(routes_map) as client:
        account = await connect_hh_account(session, user, "code-1", client=client)

    assert account.access_token.startswith("gcm1:")
    assert decrypt(account.access_token) == "access-1"
    assert decrypt(account.refresh_token) == "refresh-1"
    assert account.external_login == "user@example.com"
    assert account.status == "active"
    assert account.expires_at is not None
    assert account.meta["hh_resume_id"] == "r-main"
    assert account.meta["hh_resume_title"] == "Python-разработчик"
    assert account.meta["hh_resumes_count"] == 2


async def test_connect_hh_account_reuses_existing_account(session, monkeypatch):
    _hh_settings(monkeypatch)
    user = await _make_user(session)
    routes_map = {
        ("POST", "/token"): httpx.Response(200, json={"access_token": "a1"}),
        ("GET", "/me"): httpx.Response(200, json={"id": "77"}),
        ("GET", "/resumes/mine"): httpx.Response(200, json={"items": []}),
    }
    async with _hh_client(routes_map) as client:
        first = await connect_hh_account(session, user, "code-1", client=client)
        routes_map[("POST", "/token")] = httpx.Response(200, json={"access_token": "a2"})
        second = await connect_hh_account(session, user, "code-2", client=client)

    assert first.id == second.id
    assert decrypt(second.access_token) == "a2"


async def test_ensure_access_token_returns_fresh_token(session):
    user = await _make_user(session)
    account = PlatformAccount(
        user_id=user.id,
        platform="hh",
        access_token=encrypt("valid"),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    session.add(account)
    await session.flush()

    assert await ensure_access_token(session, account) == "valid"


async def test_ensure_access_token_refreshes_expired_token(session, monkeypatch):
    _hh_settings(monkeypatch)
    user = await _make_user(session)
    account = PlatformAccount(
        user_id=user.id,
        platform="hh",
        access_token=encrypt("old"),
        refresh_token=encrypt("refresh-1"),
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    session.add(account)
    await session.flush()

    routes_map = {
        ("POST", "/token"): httpx.Response(
            200, json={"access_token": "fresh", "refresh_token": "refresh-2", "expires_in": 3600}
        )
    }
    async with _hh_client(routes_map) as client:
        assert await ensure_access_token(session, account, client=client) == "fresh"

    assert decrypt(account.refresh_token) == "refresh-2"
    assert account.status == "active"
    assert account.token_expired is False


async def test_ensure_access_token_marks_expired_without_refresh(session):
    user = await _make_user(session)
    account = PlatformAccount(
        user_id=user.id,
        platform="hh",
        access_token=encrypt("old"),
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    session.add(account)
    await session.flush()

    assert await ensure_access_token(session, account) is None
    assert account.status == "expired"


async def test_select_hh_resume_rejects_unknown_id(session, monkeypatch):
    _hh_settings(monkeypatch)
    user = await _make_user(session)
    account = PlatformAccount(
        user_id=user.id,
        platform="hh",
        access_token=encrypt("valid"),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    session.add(account)
    await session.flush()

    routes_map = {("GET", "/resumes/mine"): httpx.Response(200, json={"items": [{"id": "r1"}]})}
    async with _hh_client(routes_map) as client:
        selected = await select_hh_resume(session, account, "r1", client=client)
        assert selected["id"] == "r1"
        assert account.meta["hh_resume_id"] == "r1"
        with pytest.raises(HHOAuthError):
            await select_hh_resume(session, account, "missing", client=client)


async def test_callback_page_reports_user_error(client):
    response = await client.get(
        "/api/platforms/hh/callback",
        params={"error": "access_denied", "error_description": "Пользователь отменил"},
    )
    assert response.status_code == 400
    assert "отменена" in response.text


async def test_callback_rejects_broken_state(client):
    response = await client.get(
        "/api/platforms/hh/callback", params={"code": "c", "state": "broken"}
    )
    assert response.status_code == 400
    assert "hh.ru" in response.text


async def test_callback_connects_account_and_shows_success(client, session, monkeypatch):
    user = await _make_user(session)
    user_id = user.id
    await session.commit()
    state = create_access_token(user_id, role="hh_oauth")
    calls: list[str] = []

    async def fake_connect(db, target_user, code):
        calls.append(code)
        account = PlatformAccount(user_id=target_user.id, platform="hh", status="active")
        db.add(account)
        await db.flush()
        return account

    monkeypatch.setattr(routes, "connect_hh_account", fake_connect)
    response = await client.get(
        "/api/platforms/hh/callback", params={"code": "code-1", "state": state}
    )

    assert response.status_code == 200
    assert calls == ["code-1"]
    assert "подключён" in response.text
