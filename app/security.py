"""JWT, проверка подписи Telegram, пароли администратора, 2FA (TOTP)."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl

import jwt
import pyotp

from app.config import settings

ALGORITHM = "HS256"


# --- JWT -----------------------------------------------------------------
def create_access_token(subject: str | int, *, role: str = "user", ttl_minutes: int | None = None) -> str:
    now = datetime.now(timezone.utc)
    ttl = ttl_minutes if ttl_minutes is not None else settings.jwt_ttl_minutes
    payload = {
        "sub": str(subject),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:  # noqa: PERF203
        raise ValueError(f"invalid token: {exc}") from exc


# --- Telegram ------------------------------------------------------------
def verify_webapp_init_data(init_data: str, bot_token: str | None = None) -> dict[str, Any]:
    """Проверка подписи Telegram WebApp initData (HMAC-SHA256 с секретом из токена).

    Возвращает распарсенные поля. Бросает ValueError при неверной подписи или
    истёкшем сроке (24 часа).
    """
    token = bot_token or settings.bot_token
    if not token:
        raise ValueError("bot token is not configured")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise ValueError("hash is missing")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        raise ValueError("invalid signature")

    auth_date = pairs.get("auth_date")
    if auth_date and time.time() - int(auth_date) > 86400:
        raise ValueError("init data expired")
    return pairs


def verify_login_widget(data: dict[str, Any], bot_token: str | None = None) -> bool:
    """Проверка hash для Telegram Login Widget."""
    token = bot_token or settings.bot_token
    if not token:
        return False
    received = data.get("hash")
    if not received:
        return False
    check = {k: v for k, v in data.items() if k != "hash"}
    data_check_string = "\n".join(f"{k}={check[k]}" for k in sorted(check))
    secret_key = hashlib.sha256(token.encode()).digest()
    expected = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received)


# --- Пароли администратора ----------------------------------------------
def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260_000).hex()
    return f"pbkdf2${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$", 2)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260_000).hex()
    return hmac.compare_digest(candidate, digest)


def check_admin_credentials(login: str, password: str) -> bool:
    if not hmac.compare_digest(login, settings.admin_login):
        return False
    return hmac.compare_digest(password, settings.admin_password)


def verify_totp(code: str) -> bool:
    if not settings.admin_totp_secret:
        return True  # 2FA не настроена
    return pyotp.TOTP(settings.admin_totp_secret).verify(code or "", valid_window=1)


def totp_provisioning_uri() -> str | None:
    if not settings.admin_totp_secret:
        return None
    return pyotp.TOTP(settings.admin_totp_secret).provisioning_uri(
        name=settings.admin_login, issuer_name=settings.app_name
    )
