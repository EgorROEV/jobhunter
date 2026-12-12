"""Безопасность: JWT, подпись Telegram, пароли, TOTP."""
from __future__ import annotations

import hashlib
import hmac
import time
from urllib.parse import urlencode

import pyotp
import pytest

from app.config import settings
from app.security import (
    check_admin_credentials,
    create_access_token,
    decode_token,
    hash_password,
    verify_login_widget,
    verify_password,
    verify_totp,
    verify_webapp_init_data,
)


def _sign_init_data(fields: dict[str, str], token: str) -> str:
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    signature = hmac.new(secret, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": signature})


def test_jwt_roundtrip_and_expiry():
    token = create_access_token(42, role="admin", ttl_minutes=5)
    payload = decode_token(token)
    assert payload["sub"] == "42"
    assert payload["role"] == "admin"

    expired = create_access_token(42, ttl_minutes=-1)
    with pytest.raises(ValueError):
        decode_token(expired)

    with pytest.raises(ValueError):
        decode_token("not-a-jwt")


def test_webapp_init_data_verification():
    token = "123456:ABCDEF-test-token"
    fields = {
        "auth_date": str(int(time.time())),
        "query_id": "AAH1",
        "user": '{"id": 555, "first_name": "Иван"}',
    }
    valid = _sign_init_data(fields, token)
    parsed = verify_webapp_init_data(valid, bot_token=token)
    assert parsed["query_id"] == "AAH1"
    assert "hash" not in parsed

    with pytest.raises(ValueError):
        verify_webapp_init_data(valid.replace("AAH1", "AAH2"), bot_token=token)

    stale = {**fields, "auth_date": str(int(time.time()) - 100_000)}
    with pytest.raises(ValueError):
        verify_webapp_init_data(_sign_init_data(stale, token), bot_token=token)


def test_login_widget_verification():
    token = settings.bot_token or "123456:LOGIN-TOKEN"
    data = {"id": "777", "first_name": "Пётр", "auth_date": str(int(time.time()))}
    check = "\n".join(f"{k}={data[k]}" for k in sorted(data))
    signature = hmac.new(
        hashlib.sha256(token.encode()).digest(), check.encode(), hashlib.sha256
    ).hexdigest()
    assert verify_login_widget({**data, "hash": signature}, bot_token=token) is True
    assert verify_login_widget({**data, "hash": "bad"}, bot_token=token) is False


def test_password_hashing():
    stored = hash_password("s3cret!")
    assert stored.startswith("pbkdf2$")
    assert verify_password("s3cret!", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("s3cret!", "broken")


def test_admin_credentials_follow_settings():
    assert check_admin_credentials(settings.admin_login, settings.admin_password)
    assert not check_admin_credentials(settings.admin_login, "nope")


def test_totp_verification(monkeypatch):
    assert verify_totp("") is True  # 2FA выключена
    secret = pyotp.random_base32()
    monkeypatch.setattr(settings, "admin_totp_secret", secret)
    totp = pyotp.TOTP(secret)
    assert verify_totp(totp.now()) is True
    assert verify_totp("000000") is False
    monkeypatch.setattr(settings, "admin_totp_secret", None)
