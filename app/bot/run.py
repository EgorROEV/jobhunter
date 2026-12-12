"""Запуск Telegram-бота: aiogram + middleware (БД, антифлуд)."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Message, TelegramObject

from app.bot.handlers import router
from app.config import settings
from app.db import dispose_db, get_session_factory, init_db
from app.services import notifications
from app.services.users import get_or_create

logger = logging.getLogger(__name__)

_bot: Bot | None = None


def get_bot() -> Bot:
    global _bot
    if _bot is None:
        if not settings.bot_token:
            raise RuntimeError("BOT_TOKEN не задан — бот не может быть запущен")
        _bot = Bot(
            token=settings.bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
    return _bot


class DbSessionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        async with get_session_factory()() as session:
            user = None
            if tg_user is not None and not tg_user.is_bot:
                user = await get_or_create(
                    session,
                    tg_user.id,
                    username=tg_user.username,
                    full_name=tg_user.full_name,
                )
            data["session"] = session
            data["user"] = user
            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise


class ThrottleMiddleware(BaseMiddleware):
    """Простая защита от флуда: не более N сообщений за окно."""

    def __init__(self, rate: int = 15, window: float = 10.0):
        self.rate = rate
        self.window = window
        self._hits: dict[int, deque[float]] = defaultdict(deque)
        self._warned: dict[int, float] = {}

    async def __call__(self, handler, event, data):  # noqa: ANN001
        message = event if isinstance(event, Message) else data.get("event_message")
        user = data.get("event_from_user")
        if message is None or user is None:
            return await handler(event, data)
        now = time.monotonic()
        hits = self._hits[user.id]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if len(hits) >= self.rate:
            if now - self._warned.get(user.id, 0) > 30:
                self._warned[user.id] = now
                await message.answer("Слишком много сообщений подряд. Подождите несколько секунд.")
            return None
        hits.append(now)
        return await handler(event, data)


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.message.middleware(DbSessionMiddleware())
    dp.callback_query.middleware(DbSessionMiddleware())
    dp.pre_checkout_query.middleware(DbSessionMiddleware())
    dp.message.middleware(ThrottleMiddleware())
    dp.include_router(router)
    return dp


async def _bot_sender(telegram_id: int, text: str) -> None:
    await get_bot().send_message(telegram_id, text, parse_mode=None)


async def run_polling() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    await init_db()
    bot = get_bot()
    dp = build_dispatcher()
    notifications.register_sender(_bot_sender)
    me = await bot.get_me()
    logger.info("bot @%s started", me.username)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        notifications.register_sender(None)
        await bot.session.close()
        await dispose_db()
        logger.info("bot stopped")


def main() -> None:
    try:
        asyncio.run(run_polling())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
