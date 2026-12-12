"""Интеграция с hh.ru: поиск вакансий (открытый API) и отклики (OAuth)."""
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

API = "https://api.hh.ru"
TOKEN_URL = "https://api.hh.ru/token"
USER_AGENT = "AutoResumeBot/1.0 (support@autoresume.local)"


class HHAdapter(PlatformAdapter):
    name = "hh"
    title = "hh.ru"
    supports_auto_apply = True
    requires_auth = True

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=20.0,
                headers={"User-Agent": USER_AGENT, "HH-User-Agent": USER_AGENT},
            )
        return self._client

    async def search(self, flt: VacancyFilter, limit: int = 20) -> list[VacancyData]:
        params: dict[str, str | int] = {
            "text": flt.text or "",
            "per_page": min(limit, 100),
            "page": 0,
            "order_by": "publication_time",
        }
        if flt.region and flt.region.isdigit():
            params["area"] = flt.region
        if flt.salary_min:
            params["salary"] = flt.salary_min
            params["only_with_salary"] = "true"
        if flt.employment:
            params["employment"] = flt.employment
        if flt.schedule:
            params["schedule"] = flt.schedule
        try:
            response = await self._http().get(f"{API}/vacancies", params=params)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("hh search failed: %s", exc)
            return []

        result: list[VacancyData] = []
        for item in payload.get("items", []):
            salary = item.get("salary") or {}
            amount = salary.get("from") or salary.get("to")
            snippet = item.get("snippet") or {}
            description = " ".join(
                filter(None, [snippet.get("requirement"), snippet.get("responsibility")])
            )
            vacancy = VacancyData(
                platform=self.name,
                external_id=str(item.get("id")),
                title=item.get("name") or "",
                company=(item.get("employer") or {}).get("name"),
                salary=amount,
                currency=(salary.get("currency") or "RUR").replace("RUR", "RUB"),
                url=item.get("alternate_url"),
                description=description,
                region=(item.get("area") or {}).get("name"),
                employment=(item.get("employment") or {}).get("name"),
                schedule=(item.get("schedule") or {}).get("name"),
                published_at=_parse_dt(item.get("published_at")),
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
        if not access_token:
            return ApplyResult(
                ok=False,
                status="manual",
                message=cover_letter or resume_text,
                error="Аккаунт hh не подключён",
            )
        resume_id = (vacancy.raw or {}).get("_hh_resume_id")
        if not resume_id:
            return ApplyResult(
                ok=False,
                status="manual",
                message=cover_letter or resume_text,
                error="Не указан идентификатор резюме hh (hh_resume_id)",
            )
        try:
            response = await self._http().post(
                f"{API}/negotiations",
                params={"vacancy_id": vacancy.external_id, "resume_id": resume_id},
                json={"message": (cover_letter or resume_text)[:5000]},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if response.is_success:
                data = response.json() if response.content else {}
                return ApplyResult(
                    ok=True, status="sent", external_id=str(data.get("id", "")) or None
                )
            return ApplyResult(
                ok=False,
                status="failed",
                error=_error_text(response),
            )
        except httpx.HTTPError as exc:
            return ApplyResult(ok=False, status="failed", error=f"Сеть hh: {exc}")


def _error_text(response: httpx.Response) -> str:
    """Человекочитаемая ошибка API hh: поле errors/description либо тело ответа."""
    status = response.status_code
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        details = [
            str(item.get("value") or item.get("description") or "")
            for item in payload.get("errors") or []
            if isinstance(item, dict)
        ]
        details = [item for item in details if item]
        reason = (
            " ".join(details)
            or payload.get("description")
            or payload.get("error_description")
            or payload.get("error")
        )
        if reason:
            return f"hh вернул {status}: {reason}"
    return f"hh вернул {status}: {response.text[:300]}"


def _parse_dt(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
