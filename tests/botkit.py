"""Минимальный фейковый Bot/сессия для тестов обработчиков бота."""
from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Chat, Message, User as TgUser

BOT_ID = 424242
TG_USER = TgUser(id=770077, is_bot=False, first_name="Тест", username="tester")
CHAT = Chat(id=770077, type="private")


class RecordedSend:
    def __init__(self, method, text: str, markup) -> None:
        self.method = method
        self.text = text
        self.markup = markup

    def __repr__(self) -> str:  # pragma: no cover - удобство отладки
        return f"<send {self.method}: {self.text[:60]!r}>"


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[RecordedSend] = []
        self.counter = 0

    def _next_id(self) -> int:
        self.counter += 1
        return self.counter

    async def make_request(self, bot, method, timeout=None):  # noqa: ANN001
        name = type(method).__name__
        text = getattr(method, "text", None) or getattr(method, "title", "") or ""
        markup = getattr(method, "reply_markup", None)
        self.sent.append(RecordedSend(name, text, markup))
        if name in ("SendMessage", "EditMessageText"):
            from aiogram.types import InlineKeyboardMarkup

            return Message(
                message_id=self._next_id(),
                date=datetime.now(timezone.utc),
                chat=CHAT,
                text=text,
                reply_markup=markup if isinstance(markup, InlineKeyboardMarkup) else None,
                from_user=TgUser(id=BOT_ID, is_bot=True, first_name="bot"),
            )
        return True

    async def stream_content(self, *args, **kwargs) -> AsyncGenerator[bytes, None]:  # noqa: ANN002
        if False:  # pragma: no cover
            yield b""

    async def close(self) -> None:
        return None

    @property
    def texts(self) -> list[str]:
        return [item.text for item in self.sent]


def make_bot() -> tuple[Bot, FakeSession]:
    session = FakeSession()
    bot = Bot(token="123456:TEST-BOT-TOKEN", session=session)
    return bot, session


def make_message(bot: Bot, text: str = "") -> Message:
    message = Message(
        message_id=1,
        date=datetime.now(timezone.utc),
        chat=CHAT,
        from_user=TG_USER,
        text=text,
    )
    return message.as_(bot)


def make_callback(bot: Bot, message: Message, data: str) -> CallbackQuery:
    callback = CallbackQuery(
        id="cb-1",
        from_user=TG_USER,
        chat_instance="chat-instance",
        data=data,
        message=message,
    )
    return callback.as_(bot)


def make_state() -> FSMContext:
    return FSMContext(
        storage=MemoryStorage(),
        key=StorageKey(bot_id=BOT_ID, chat_id=CHAT.id, user_id=TG_USER.id),
    )
