"""Шифрование токенов платформ: AES-256-GCM с ключом из окружения."""
from __future__ import annotations

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings

_PREFIX = "gcm1:"


def _key() -> bytes:
    raw = settings.token_encryption_key
    if raw:
        for decoder in (base64.b64decode, bytes.fromhex):
            try:
                data = decoder(raw)
            except Exception:  # noqa: BLE001 - неверный формат, пробуем следующий
                continue
            if len(data) == 32:
                return data
        data = hashlib.sha256(raw.encode()).digest()
        return data
    # Dev-режим: ключ детерминированно выводится из jwt_secret.
    return hashlib.sha256(f"autoresume:{settings.jwt_secret}".encode()).digest()


def encrypt(plaintext: str | None) -> str | None:
    if plaintext is None:
        return None
    nonce = os.urandom(12)
    ciphertext = AESGCM(_key()).encrypt(nonce, plaintext.encode(), None)
    return _PREFIX + base64.b64encode(nonce + ciphertext).decode()


def decrypt(value: str | None) -> str | None:
    if value is None:
        return None
    if not value.startswith(_PREFIX):
        # Значение без префикса считается уже расшифрованным (совместимость).
        return value
    blob = base64.b64decode(value[len(_PREFIX):])
    return AESGCM(_key()).decrypt(blob[:12], blob[12:], None).decode()


def mask(value: str | None, keep: int = 4) -> str:
    if not value:
        return "—"
    if len(value) <= keep:
        return "*" * len(value)
    return "*" * (len(value) - keep) + value[-keep:]
