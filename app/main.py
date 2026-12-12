"""Точка входа FastAPI-приложения AutoResume."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.api import admin, payments, routes
from app.config import settings
from app.db import dispose_db, init_db
from app.services.worker import AutoApplyWorker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("autoresume")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    worker: AutoApplyWorker | None = None
    bot_task: asyncio.Task | None = None
    if settings.worker_enabled:
        worker = AutoApplyWorker()
        await worker.start()
    if settings.bot_run_with_api and settings.bot_token:
        from app.bot.run import run_polling

        bot_task = asyncio.create_task(run_polling())
    logger.info("AutoResume API started (env=%s)", settings.env)
    try:
        yield
    finally:
        if worker:
            await worker.stop()
        if bot_task:
            bot_task.cancel()
            try:
                await bot_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        await dispose_db()
        logger.info("AutoResume API stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title="AutoResume API",
        version="1.0.0",
        description=(
            "Telegram-бот поиска работы: профиль, AI-резюме, отклики на hh.ru/SuperJob/"
            "Работа России, лимиты, подписки и админ-панель."
        ),
        lifespan=lifespan,
    )
    app.include_router(routes.router)
    app.include_router(payments.router)
    app.include_router(admin.router)

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index() -> HTMLResponse:
        return HTMLResponse(
            """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>AutoResume</title><meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:#0f172a;color:#e2e8f0;
display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0}
.box{max-width:560px;padding:32px;background:#111a2e;border:1px solid #1e293b;border-radius:16px}
h1{margin:0 0 8px;font-size:26px}p{color:#94a3b8;line-height:1.6}
a{color:#60a5fa}</style></head><body><div class="box">
<h1>AutoResume</h1>
<p>Бот автоматизирует поиск работы: AI-резюме под вакансию, отклики на hh.ru,
SuperJob и «Работа России», дневные лимиты и аналитика откликов.</p>
<p><a href="/docs">API-документация</a> · <a href="/admin/login">Админ-панель</a> ·
<a href="/api/health">Состояние сервиса</a></p>
<p>Бот запускается командой <code>python -m app.bot.run</code> после указания
<code>BOT_TOKEN</code> в окружении.</p>
</div></body></html>"""
        )

    return app


app = create_app()
