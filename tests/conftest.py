"""Общие фикстуры тестов: тестовая БД, приложение, HTTP-клиент."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="autoresume-tests-"))
os.environ.update(
    {
        "DATABASE_URL": f"sqlite+aiosqlite:///{_TMP / 'test.db'}",
        "JWT_SECRET": "test-secret-key-for-tests",
        "ALLOW_DEV_AUTH": "true",
        "AI_FORCE_TEMPLATE": "true",
        "WORKER_ENABLED": "false",
        "PAYMENT_WEBHOOK_SECRET": "test-webhook-secret",
        "ADMIN_LOGIN": "admin",
        "ADMIN_PASSWORD": "admin-test-password",
        "ENV": "test",
    }
)

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.db import dispose_db, init_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import (  # noqa: E402
    AppSetting,
    Application,
    Base,
    DailyLimit,
    LogEntry,
    Message,
    Payment,
    PlatformAccount,
    Resume,
    Subscription,
    User,
    Vacancy,
)
from app.db import get_session_factory  # noqa: E402

TABLES = [
    Message,
    Application,
    Resume,
    Payment,
    Subscription,
    DailyLimit,
    LogEntry,
    PlatformAccount,
    Vacancy,
    AppSetting,
    User,
]


@pytest_asyncio.fixture(scope="session")
async def prepared_db():
    await init_db()
    yield
    await dispose_db()


@pytest_asyncio.fixture(autouse=True)
async def clean_tables(prepared_db):
    async with get_session_factory()() as session:
        for model in TABLES:
            await session.execute(delete(model))
        await session.commit()
    yield


@pytest_asyncio.fixture
async def app():
    application = create_app()
    return application


@pytest_asyncio.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def session():
    async with get_session_factory()() as db:
        yield db


@pytest_asyncio.fixture
async def auth_headers(client):
    response = await client.post("/api/auth/telegram", json={"telegram_id": 100500})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
