"""Интеграция с SuperJob: поиск вакансий по API-ключу.

У SuperJob нет публичного метода отклика, поэтому отклики формируются как
готовое сопроводительное письмо для ручной отправки.
"""
from __future__ import annotations

import logging
from datetime import datetime

import httpx

from app.services.platforms.base import (
    ApplyResult,
    PlatformAdapter,
    VacancyData,
    VacancyFilter,
)

logger = logging.getLogger(__name__)

API = "https://api.superjob.ru/2.0"


class SuperJobAdapter(PlatformAdapter):
    name = "superjob"
    title = "SuperJob"
    supports_auto_apply = False
    requires_auth = False

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            headers = {}
            if self.settings.superjob_api_key:
                headers["X-Api-App-Id"] = self.settings.superjob_api_key
            self._client = httpx.AsyncClient(timeout=20.0, headers=headers)
        return self._client

    async def search(self, flt: VacancyFilter, limit: int = 20) -> list[VacancyData]:
        if not self.settings.superjob_api_key:
            logger.info("superjob: API-ключ не задан, поиск пропущен")
            return []
        params: dict[str, str | int] = {
            "keyword": flt.text or "",
            "count": min(limit, 100),
            "page": 0,
        }
        if flt.salary_min:
            params["payment_from"] = flt.salary_min
        try:
            response = await self._http().get(f"{API}/vacancies/", params=params)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("superjob search failed: %s", exc)
            return []

        result: list[VacancyData] = []
        for item in payload.get("objects", []):
            salary = item.get("payment_from") or item.get("payment_to")
            vacancy = VacancyData(
                platform=self.name,
                external_id=str(item.get("id")),
                title=item.get("profession") or "",
                company=item.get("firm_name"),
                salary=salary,
                currency="RUB",
                url=item.get("link"),
                description=item.get("candidat") or item.get("work"),
                region=(item.get("town") or {}).get("title"),
                employment=(item.get("type_of_work") or {}).get("title"),
                schedule=(item.get("place_of_work") or {}).get("title"),
                published_at=_parse_dt(item.get("date_published")),
                raw=item,
            )
            if flt.matches(vacancy):
                result.append(vacancy)
        return result

    async def apply(
        self,
        access_token: str | None,
        vacancy: VacancyData,
        resume_text: str,
        cover_letter: str | None,
    ) -> ApplyResult:
        return ApplyResult(
            ok=False,
            status="manual",
            message=cover_letter or resume_text,
            error="SuperJob не предоставляет API отклика — письмо готово к отправке вручную",
        )


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromtimestamp(int(value))
    except (TypeError, ValueError, OSError):
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
