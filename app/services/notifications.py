"""Уведомления пользователю через Telegram.

Бот регистрирует функцию отправки при старте; если бот не запущен
(например, API работает отдельно), уведомления складываются в лог.
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

Sender = Callable[[int, str], Awaitable[None]]
_sender: Sender | None = None


def register_sender(sender: Sender | None) -> None:
    global _sender
    _sender = sender


async def notify(telegram_id: int, text: str) -> bool:
    if _sender is None:
        logger.info("notification (no bot sender) -> %s: %s", telegram_id, text[:120])
        return False
    try:
        await _sender(telegram_id, text)
        return True
    except Exception as exc:  # noqa: BLE001 - уведомление не должно ронять сценарий
        logger.warning("notification to %s failed: %s", telegram_id, exc)
        return False
