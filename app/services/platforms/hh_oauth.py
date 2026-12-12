"""hh.ru OAuth: авторизация, обмен кода, refresh и выбор резюме."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.crypto import decrypt, encrypt
from app.models import PlatformAccount, User
from app.security import create_access_token, decode_token
from app.services.users import log

logger = logging.getLogger(__name__)

AUTHORIZE_URL = "https://hh.ru/oauth/authorize"
TOKEN_URL = "https://api.hh.ru/token"
API_BASE = "https://api.hh.ru"
USER_AGENT = "AutoResumeBot/1.0 (support@autoresume.local)"


class HHOAuthError(RuntimeError):
    """Ошибка OAuth/API hh, пригодная для показа пользователю."""


def _headers() -> dict[str, str]:
    return {"User-Agent": USER_AGENT, "HH-User-Agent": USER_AGENT}


class HHOAuth:
    """Небольшой клиент hh OAuth. Клиент можно подменить в тестах."""

    def __init__(self, config=None, client: httpx.AsyncClient | None = None) -> None:
        self.config = config or settings
        self._client = client
        self._owns_client = client is None

    async def __aenter__(self) -> "HHOAuth":
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=20.0, headers=_headers())
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:  # noqa: ANN001
        if self._owns_client and self._client is not None:
            await self._client.aclose()
        self._client = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("HHOAuth must be used as an async context manager")
        return self._client

    async def _post_token(self, data: dict[str, str]) -> dict[str, Any]:
        try:
            response = await self.client.post(TOKEN_URL, data=data)
        except httpx.HTTPError as exc:
            raise HHOAuthError(f"Сеть hh: {exc}") from exc
        if not response.is_success:
            raise HHOAuthError(_response_error(response))
        try:
            payload = response.json()
        except ValueError as exc:
            raise HHOAuthError("hh вернул некорректный ответ токена") from exc
        if not payload.get("access_token"):
            raise HHOAuthError("hh не вернул access_token")
        return payload

    async def exchange_code(self, code: str) -> dict[str, Any]:
        if not self.config.hh_client_id or not self.config.hh_client_secret:
            raise HHOAuthError("hh.ru не настроен: нужны HH_CLIENT_ID и HH_CLIENT_SECRET")
        return await self._post_token(
            {
                "grant_type": "authorization_code",
                "client_id": self.config.hh_client_id,
                "client_secret": self.config.hh_client_secret,
                "code": code,
                "redirect_uri": self.config.hh_redirect_uri,
            }
        )

    async def refresh(self, refresh_token: str) -> dict[str, Any]:
        if not self.config.hh_client_id or not self.config.hh_client_secret:
            raise HHOAuthError("hh.ru не настроен: нужны HH_CLIENT_ID и HH_CLIENT_SECRET")
        return await self._post_token(
            {
                "grant_type": "refresh_token",
                "client_id": self.config.hh_client_id,
                "client_secret": self.config.hh_client_secret,
                "refresh_token": refresh_token,
            }
        )

    async def _get(self, path: str, access_token: str) -> dict[str, Any]:
        try:
            response = await self.client.get(
                f"{API_BASE}{path}",
                headers={**_headers(), "Authorization": f"Bearer {access_token}"},
            )
        except httpx.HTTPError as exc:
            raise HHOAuthError(f"Сеть hh: {exc}") from exc
        if not response.is_success:
            raise HHOAuthError(_response_error(response))
        try:
            payload = response.json()
        except ValueError as exc:
            raise HHOAuthError("hh вернул некорректный JSON") from exc
        return payload if isinstance(payload, dict) else {}

    async def me(self, access_token: str) -> dict[str, Any]:
        return await self._get("/me", access_token)

    async def resumes(self, access_token: str) -> list[dict[str, Any]]:
        payload = await self._get("/resumes/mine", access_token)
        items = payload.get("items") or []
        return [item for item in items if isinstance(item, dict)]


def build_authorize_url(user_id: int) -> str:
    """Ссылка на hh OAuth с подписанным короткоживущим state."""
    if not settings.hh_client_id or not settings.hh_client_secret:
        raise HHOAuthError("hh.ru не настроен: нужны HH_CLIENT_ID и HH_CLIENT_SECRET")
    state = create_access_token(user_id, role="hh_oauth", ttl_minutes=10)
    params = {
        "response_type": "code",
        "client_id": settings.hh_client_id,
        "redirect_uri": settings.hh_redirect_uri,
        "state": state,
    }
    return AUTHORIZE_URL + "?" + urlencode(params)


def decode_state(state: str) -> int:
    try:
        payload = decode_token(state)
    except ValueError as exc:
        raise HHOAuthError("Ссылка авторизации истекла или повреждена") from exc
    if payload.get("role") != "hh_oauth":
        raise HHOAuthError("Неверный тип авторизации")
    try:
        return int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HHOAuthError("В ссылке нет пользователя") from exc


def _response_error(response: httpx.Response) -> str:
    """Аккуратная ошибка hh без утечки токенов."""
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        reason = (
            payload.get("error_description")
            or payload.get("description")
            or payload.get("error")
        )
        if reason:
            return f"hh вернул {response.status_code}: {reason}"
        errors = payload.get("errors")
        if isinstance(errors, list):
            details = [
                str(item.get("value") or item.get("description") or "")
                for item in errors
                if isinstance(item, dict)
            ]
            details = [item for item in details if item]
            if details:
                return f"hh вернул {response.status_code}: {' '.join(details)}"
    return f"hh вернул {response.status_code}"


def _apply_tokens(account: PlatformAccount, tokens: dict[str, Any]) -> None:
    access = tokens.get("access_token")
    if not access:
        raise HHOAuthError("hh не вернул access_token")
    account.access_token = encrypt(str(access))
    refresh = tokens.get("refresh_token")
    if refresh:
        account.refresh_token = encrypt(str(refresh))
    expires_in = tokens.get("expires_in")
    if expires_in:
        try:
            lifetime = max(int(expires_in) - 60, 0)
            account.expires_at = datetime.now(timezone.utc) + timedelta(seconds=lifetime)
        except (TypeError, ValueError):
            account.expires_at = None
    account.status = "active"


def pick_resume(resumes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Предпочитает опубликованное резюме, иначе берёт первое."""
    if not resumes:
        return None
    published = [
        item
        for item in resumes
        if str((item.get("status") or {}).get("id") or "").lower() == "published"
    ]
    return (published or resumes)[0]


def _resume_title(resume: dict[str, Any]) -> str:
    return str(resume.get("title") or resume.get("name") or "Без названия")


def _set_selected_resume(account: PlatformAccount, resume: dict[str, Any] | None) -> None:
    meta = dict(account.meta or {})
    if resume is None:
        meta.pop("hh_resume_id", None)
        meta.pop("hh_resume_title", None)
    else:
        meta["hh_resume_id"] = str(resume.get("id"))
        meta["hh_resume_title"] = _resume_title(resume)
    account.meta = meta


async def connect_hh_account(
    session: AsyncSession,
    user: User,
    code: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> PlatformAccount:
    """Обменивает code на токены, сохраняет аккаунт и выбранное резюме."""
    async with HHOAuth(client=client) as oauth:
        tokens = await oauth.exchange_code(code)
        access = str(tokens["access_token"])
        try:
            me = await oauth.me(access)
        except HHOAuthError as exc:
            logger.warning("hh /me failed: %s", exc)
            me = {}
        try:
            resumes = await oauth.resumes(access)
        except HHOAuthError as exc:
            logger.warning("hh resumes failed: %s", exc)
            resumes = []

    account = await session.scalar(
        select(PlatformAccount).where(
            PlatformAccount.user_id == user.id, PlatformAccount.platform == "hh"
        )
    )
    if account is None:
        account = PlatformAccount(user_id=user.id, platform="hh")
        session.add(account)

    _apply_tokens(account, tokens)
    account.external_login = (
        me.get("email") or me.get("phone") or (str(me.get("id")) if me.get("id") else None)
    )
    meta = dict(account.meta or {})
    meta["hh_resumes_count"] = len(resumes)
    if me.get("id"):
        meta["hh_user_id"] = str(me["id"])
    account.meta = meta
    _set_selected_resume(account, pick_resume(resumes))
    await session.flush()
    await log(session, user.id, "platform_connected", {"platform": "hh", "source": "oauth"})
    return account


async def ensure_access_token(
    session: AsyncSession,
    account: PlatformAccount,
    *,
    client: httpx.AsyncClient | None = None,
) -> str | None:
    """Возвращает рабочий access_token, обновляя его при истечении."""
    if not account.access_token:
        return None
    if not account.token_expired:
        return decrypt(account.access_token)

    refresh_token = decrypt(account.refresh_token)
    if not refresh_token:
        account.status = "expired"
        await session.flush()
        return None

    try:
        async with HHOAuth(client=client) as oauth:
            tokens = await oauth.refresh(refresh_token)
        _apply_tokens(account, tokens)
        await session.flush()
        return decrypt(account.access_token)
    except HHOAuthError as exc:
        logger.warning("hh token refresh failed: %s", exc)
        account.status = "expired"
        await session.flush()
        return None


async def fetch_hh_resumes(
    session: AsyncSession,
    account: PlatformAccount,
    *,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    access_token = await ensure_access_token(session, account, client=client)
    if not access_token:
        raise HHOAuthError("Токен hh истёк — подключите аккаунт заново")
    async with HHOAuth(client=client) as oauth:
        return await oauth.resumes(access_token)


async def select_hh_resume(
    session: AsyncSession,
    account: PlatformAccount,
    resume_id: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    resumes = await fetch_hh_resumes(session, account, client=client)
    selected = next((item for item in resumes if str(item.get("id")) == str(resume_id)), None)
    if selected is None:
        raise HHOAuthError("Резюме hh не найдено — обновите список")
    _set_selected_resume(account, selected)
    await session.flush()
    return selected
