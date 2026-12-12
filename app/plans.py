"""Тарифы и их возможности (раздел 17.2 ТЗ)."""
from __future__ import annotations

from dataclasses import dataclass

FREE = "free"
PRO = "pro"
PREMIUM = "premium"


@dataclass(frozen=True)
class Plan:
    code: str
    title_ru: str
    title_en: str
    price_rub: int
    daily_applications: int
    ai_chat: bool
    analytics: bool
    multi_resume: bool
    features_ru: str

    @property
    def is_paid(self) -> bool:
        return self.price_rub > 0


PLANS: dict[str, Plan] = {
    FREE: Plan(
        code=FREE,
        title_ru="Free",
        title_en="Free",
        price_rub=0,
        daily_applications=5,
        ai_chat=False,
        analytics=False,
        multi_resume=False,
        features_ru="Базовое резюме, 5 откликов в день",
    ),
    PRO: Plan(
        code=PRO,
        title_ru="Pro",
        title_en="Pro",
        price_rub=990,
        daily_applications=50,
        ai_chat=True,
        analytics=False,
        multi_resume=False,
        features_ru="50 откликов в день, AI-чат, приоритетная поддержка",
    ),
    PREMIUM: Plan(
        code=PREMIUM,
        title_ru="Premium",
        title_en="Premium",
        price_rub=2490,
        daily_applications=200,
        ai_chat=True,
        analytics=True,
        multi_resume=True,
        features_ru="200 откликов в день, AI-чат, аналитика, несколько резюме",
    ),
}

PLAN_ORDER = (FREE, PRO, PREMIUM)


def get_plan(code: str | None) -> Plan:
    return PLANS.get((code or FREE).lower(), PLANS[FREE])
