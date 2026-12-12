"""Интеграция с порталом «Работа России» (Trudvsem): открытые данные, без авторизации."""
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

API = "https://opendata.trudvsem.ru/api/v1/vacancies"


class TrudvsemAdapter(PlatformAdapter):
    name = "trudvsem"
    title = "Работа России"
    supports_auto_apply = False
    requires_auth = False

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=25.0)
        return self._client

    async def search(self, flt: VacancyFilter, limit: int = 20) -> list[VacancyData]:
        params = {"text": flt.text or "", "limit": min(limit, 50), "offset": 0}
        try:
            response = await self._http().get(f"{API}/region", params=params)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("trudvsem search failed: %s", exc)
            return []

        vacancies = ((payload.get("results") or {}).get("vacancies")) or []
        result: list[VacancyData] = []
        for wrapper in vacancies:
            item = wrapper.get("vacancy") or wrapper
            company = (item.get("company") or {}).get("name")
            salary = item.get("salary")
            vacancy = VacancyData(
                platform=self.name,
                external_id=str(item.get("id") or item.get("source")),
                title=item.get("job-name") or "",
                company=company,
                salary=int(salary) if salary and str(salary).isdigit() else None,
                currency="RUB",
                url=item.get("vac_url"),
                description=item.get("vacancy-detail") or item.get("duty"),
                region=(item.get("region") or {}).get("name") if isinstance(item.get("region"), dict) else item.get("region"),
                employment=item.get("employment"),
                schedule=item.get("schedule"),
                published_at=_parse_dt(item.get("date_modify") or item.get("creation-date")),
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
            error="«Работа России» принимает отклики только на сайте — письмо готово к отправке",
        )


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
