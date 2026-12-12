"""Базовые типы адаптеров платформ поиска работы."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9+#.]+")


@dataclass
class VacancyFilter:
    text: str = ""
    region: str | None = None
    salary_min: int | None = None
    employment: str | None = None
    schedule: str | None = None
    exclude_companies: list[str] = field(default_factory=list)
    limit: int = 20

    @classmethod
    def from_dict(cls, data: dict | None) -> "VacancyFilter":
        data = data or {}
        return cls(
            text=str(data.get("text") or data.get("query") or ""),
            region=data.get("region"),
            salary_min=int(data["salary_min"]) if data.get("salary_min") else None,
            employment=data.get("employment"),
            schedule=data.get("schedule"),
            exclude_companies=[c for c in (data.get("exclude_companies") or []) if c],
            limit=int(data.get("limit") or 20),
        )

    def matches(self, vacancy: "VacancyData") -> bool:
        if self.salary_min and vacancy.salary and vacancy.salary < self.salary_min:
            return False
        if self.exclude_companies:
            company = (vacancy.company or "").lower()
            if any(excluded.lower() in company for excluded in self.exclude_companies):
                return False
        if self.region and vacancy.region:
            if self.region.lower() not in vacancy.region.lower():
                return False
        if self.text:
            haystack = " ".join(
                filter(None, [vacancy.title, vacancy.company, vacancy.description])
            ).lower()
            words = [w for w in _WORD_RE.findall(self.text.lower()) if len(w) > 2]
            # Сравниваем по началу слова: «разработчик» находит «Python-разработчик»,
            # «аналитик» — «аналитика». Это снижает число ложных отсечений.
            if words and not any(_stem(word) in haystack for word in words):
                return False
        return True


def _stem(word: str) -> str:
    return word[: max(4, len(word) // 2)]


@dataclass
class VacancyData:
    platform: str
    external_id: str
    title: str
    company: str | None = None
    salary: int | None = None
    currency: str = "RUB"
    url: str | None = None
    description: str | None = None
    region: str | None = None
    employment: str | None = None
    schedule: str | None = None
    published_at: object | None = None
    raw: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "platform": self.platform,
            "external_id": self.external_id,
            "title": self.title,
            "company": self.company,
            "salary": self.salary,
            "currency": self.currency,
            "url": self.url,
            "description": self.description,
            "region": self.region,
            "employment": self.employment,
            "schedule": self.schedule,
        }


@dataclass
class ApplyResult:
    ok: bool
    status: str  # sent | manual | failed
    external_id: str | None = None
    message: str | None = None
    error: str | None = None


class PlatformAdapter:
    """Интерфейс интеграции с площадкой поиска работы."""

    name: str = "base"
    title: str = "Платформа"
    supports_auto_apply: bool = False
    requires_auth: bool = True

    def __init__(self, settings, client=None):
        self.settings = settings
        self._client = client

    async def search(self, flt: VacancyFilter, limit: int = 20) -> list[VacancyData]:
        """Поиск вакансий. Адаптер без поддержки поиска ничего не возвращает."""
        logger.info("%s: поиск вакансий не поддерживается адаптером", self.name)
        return []

    async def apply(
        self,
        access_token: str | None,
        vacancy: VacancyData,
        resume_text: str,
        cover_letter: str | None,
    ) -> ApplyResult:
        """Отклик на вакансию. По умолчанию письмо готовится к ручной отправке."""
        return ApplyResult(
            ok=False,
            status="manual",
            message=cover_letter or resume_text,
            error=f"{self.title}: автоматический отклик не поддерживается",
        )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
