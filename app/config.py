"""Конфигурация приложения. Все значения читаются из окружения / .env."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AutoResume"
    env: str = "dev"
    public_base_url: str = "http://127.0.0.1:3000"

    # --- Хранилище -------------------------------------------------------
    database_url: str = "sqlite+aiosqlite:///./data/autoresume.db"
    # Redis зарезервирован под кэш/очередь; при пустом значении используется
    # встроенный asyncio-планировщик.
    redis_url: str | None = None

    # --- Telegram --------------------------------------------------------
    bot_token: str | None = None
    bot_username: str = "AutoResumeBot"
    # Запускать long polling вместе с API (удобно для одного процесса).
    bot_run_with_api: bool = False

    # --- Безопасность ----------------------------------------------------
    jwt_secret: str = "dev-insecure-secret-change-me"
    jwt_ttl_minutes: int = 60 * 24 * 7
    # 32 байта в base64 или hex; при пустом значении выводится из jwt_secret (dev).
    token_encryption_key: str | None = None
    admin_login: str = "admin"
    admin_password: str = "admin12345"
    admin_totp_secret: str | None = None
    # Разрешить авторизацию по Telegram ID без подписи (только для локальных тестов).
    allow_dev_auth: bool = False

    # --- AI --------------------------------------------------------------
    ai_provider: str = "openai"  # openai | yandex | gigachat | none
    ai_api_key: str | None = None
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4o-mini"
    ai_timeout: float = 45.0
    # Без ключа генератор работает в шаблонном режиме (без обращения к сети).
    ai_force_template: bool = False

    # --- Платформы -------------------------------------------------------
    hh_client_id: str | None = None
    hh_client_secret: str | None = None
    hh_redirect_uri: str = "http://127.0.0.1:3000/api/platforms/hh/callback"
    superjob_api_key: str | None = None
    # Демо-платформа с локальными вакансиями: работает без сети и ключей.
    demo_platform_enabled: bool = True

    # --- Платежи ---------------------------------------------------------
    telegram_payment_token: str | None = None
    yookassa_shop_id: str | None = None
    yookassa_secret_key: str | None = None
    stripe_secret_key: str | None = None
    payment_webhook_secret: str = "dev-webhook-secret"
    currency: str = "RUB"

    # --- Воркер ----------------------------------------------------------
    autoapply_enabled: bool = True
    worker_tick_seconds: int = 60
    worker_enabled: bool = True

    # --- Уведомления -----------------------------------------------------
    limit_warning_threshold: float = 0.8


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
