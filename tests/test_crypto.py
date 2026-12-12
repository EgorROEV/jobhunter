"""Тесты шифрования токенов платформ."""
from __future__ import annotations

import base64

import pytest
from cryptography.exceptions import InvalidTag

from app.crypto import decrypt, encrypt, mask


def test_encrypt_roundtrip_uses_random_nonce():
    token = "hh-access-token-123456"
    first = encrypt(token)
    second = encrypt(token)
    assert first != second
    assert first.startswith("gcm1:")
    assert token not in first
    assert decrypt(first) == token
    assert decrypt(second) == token


def test_encrypt_none_and_plain_compatibility():
    assert encrypt(None) is None
    assert decrypt(None) is None
    assert decrypt("already-plain") == "already-plain"


def test_tampered_ciphertext_is_rejected():
    encrypted = encrypt("secret")
    blob = bytearray(base64.b64decode(encrypted[len("gcm1:"):]))
    blob[-1] ^= 0x01
    tampered = "gcm1:" + base64.b64encode(bytes(blob)).decode()
    with pytest.raises((InvalidTag, ValueError)):
        decrypt(tampered)


def test_mask_hides_most_of_the_token():
    assert mask("abcdefghijklmnop").endswith("mnop")
    assert mask("abcdefghijklmnop").count("*") == 12
    assert mask(None) == "—"
