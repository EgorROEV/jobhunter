"""Реестр адаптеров площадок."""
from __future__ import annotations

from app.config import Settings, settings as default_settings
from app.services.platforms.base import (  # noqa: F401 - реэкспорт для удобства
    ApplyResult,
    PlatformAdapter,
    VacancyData,
    VacancyFilter,
)
from app.services.platforms.demo import DemoAdapter
from app.services.platforms.hh import HHAdapter
from app.services.platforms.superjob import SuperJobAdapter
from app.services.platforms.trudvsem import TrudvsemAdapter

ADAPTERS: dict[str, type[PlatformAdapter]] = {
    "hh": HHAdapter,
    "superjob": SuperJobAdapter,
    "trudvsem": TrudvsemAdapter,
    "demo": DemoAdapter,
}

PLATFORM_TITLES = {
    "hh": "hh.ru",
    "superjob": "SuperJob",
    "trudvsem": "Работа России",
    "demo": "Демо-площадка",
}


def supported_platforms() -> list[str]:
    return list(ADAPTERS.keys())


def get_adapter(platform: str, settings: Settings | None = None) -> PlatformAdapter:
    """Возвращает адаптер площадки.

    Если площадка недоступна (нет ключей/сети) и включена демо-площадка,
    возвращается демо-адаптер под тем же именем — функциональность бота
    остаётся рабочей в офлайн-режиме.
    """
    settings = settings or default_settings
    cls = ADAPTERS.get(platform)
    if cls is None:
        raise ValueError(f"unknown platform: {platform}")
    if platform == "demo":
        return DemoAdapter(settings, platform_name="demo")
    return cls(settings)


def demo_fallback(platform: str, settings: Settings | None = None) -> DemoAdapter:
    settings = settings or default_settings
    return DemoAdapter(settings, platform_name=platform)
