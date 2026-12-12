"""Адаптеры площадок: демо-поиск, фильтры, отклики, деградация без ключей."""
from __future__ import annotations

import httpx

from app.config import Settings
from app.services.platforms import demo_fallback, get_adapter, supported_platforms
from app.services.platforms.base import VacancyFilter
from app.services.platforms.hh import HHAdapter


async def test_demo_search_returns_fixtures():
    adapter = get_adapter("demo")
    vacancies = await adapter.search(VacancyFilter(text="", limit=10), limit=10)
    assert len(vacancies) >= 5
    assert all(v.platform == "demo" for v in vacancies)
    assert all(v.title and v.external_id for v in vacancies)


async def test_demo_search_applies_text_and_salary_filters():
    adapter = get_adapter("demo")
    python_jobs = await adapter.search(VacancyFilter(text="python", limit=20), limit=20)
    assert python_jobs
    assert any("Python" in v.title for v in python_jobs)

    well_paid = await adapter.search(VacancyFilter(salary_min=250_000, limit=20), limit=20)
    assert well_paid
    assert all(v.salary and v.salary >= 250_000 for v in well_paid)


async def test_demo_filters_exclude_companies_and_respect_limit():
    adapter = get_adapter("demo")
    filtered = await adapter.search(
        VacancyFilter(exclude_companies=["НейроЛаб"], limit=20), limit=20
    )
    assert all("НейроЛаб" not in (v.company or "") for v in filtered)
    limited = await adapter.search(VacancyFilter(limit=3), limit=3)
    assert len(limited) == 3


async def test_demo_apply_is_idempotent_by_content():
    adapter = get_adapter("demo")
    vacancy = (await adapter.search(VacancyFilter(limit=1), limit=1))[0]
    first = await adapter.apply(None, vacancy, "резюме", "письмо")
    second = await adapter.apply(None, vacancy, "резюме", "письмо")
    assert first.ok and first.status == "sent"
    assert first.external_id == second.external_id


async def test_demo_fallback_keeps_platform_name():
    adapter = demo_fallback("hh", Settings())
    vacancies = await adapter.search(VacancyFilter(text="", limit=2), limit=2)
    assert vacancies and vacancies[0].platform == "hh"


def test_registry_knows_all_platforms():
    platforms = supported_platforms()
    for name in ("hh", "superjob", "trudvsem", "demo"):
        assert name in platforms
    assert get_adapter("hh").name == "hh"
    assert get_adapter("hh").supports_auto_apply is True


async def test_hh_search_parses_response():
    payload = {
        "items": [
            {
                "id": "12345",
                "name": "Python-разработчик",
                "employer": {"name": "Ромашка"},
                "salary": {"from": 180000, "to": 250000, "currency": "RUR"},
                "alternate_url": "https://hh.ru/vacancy/12345",
                "area": {"name": "Москва"},
                "employment": {"name": "Полная занятость"},
                "schedule": {"name": "Удалённая работа"},
                "published_at": "2026-01-01T10:00:00+0300",
                "snippet": {"requirement": "Python, FastAPI", "responsibility": "Разработка API"},
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert "text=python" in str(request.url)
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HHAdapter(Settings())
        adapter._client = client
        vacancies = await adapter.search(VacancyFilter(text="python", limit=1), limit=1)
    assert len(vacancies) == 1
    vacancy = vacancies[0]
    assert vacancy.platform == "hh"
    assert vacancy.salary == 180000
    assert vacancy.currency == "RUB"
    assert vacancy.url == "https://hh.ru/vacancy/12345"
    assert "FastAPI" in (vacancy.description or "")


async def test_hh_apply_requires_connected_account_and_resume():
    adapter = HHAdapter(Settings())
    vacancy = (await get_adapter("demo").search(VacancyFilter(limit=1), limit=1))[0]
    no_token = await adapter.apply(None, vacancy, "резюме", "письмо")
    assert no_token.status == "manual"
    assert no_token.error

    vacancy.raw = {}
    with_token = await adapter.apply("token", vacancy, "резюме", "письмо")
    assert with_token.status == "manual"
    assert "hh_resume_id" in (with_token.error or "")


async def test_hh_apply_success_on_any_2xx():
    vacancy = (await get_adapter("demo").search(VacancyFilter(limit=1), limit=1))[0]
    vacancy.raw = {"_hh_resume_id": "resume-1"}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer token"
        assert "vacancy_id=" in str(request.url)
        return httpx.Response(201, json={"id": "negotiation-42"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HHAdapter(Settings())
        adapter._client = client
        result = await adapter.apply("token", vacancy, "резюме", "письмо")
    assert result.ok is True
    assert result.status == "sent"
    assert result.external_id == "negotiation-42"


async def test_hh_apply_reports_api_error_details():
    vacancy = (await get_adapter("demo").search(VacancyFilter(limit=1), limit=1))[0]
    vacancy.raw = {"_hh_resume_id": "resume-1"}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401, json={"errors": [{"value": "token expired", "type": "oauth"}]}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HHAdapter(Settings())
        adapter._client = client
        result = await adapter.apply("token", vacancy, "резюме", "письмо")
    assert result.ok is False
    assert result.status == "failed"
    assert "401" in (result.error or "")
    assert "token expired" in (result.error or "")


async def test_hh_search_survives_network_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no network")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HHAdapter(Settings())
        adapter._client = client
        vacancies = await adapter.search(VacancyFilter(text="python"), limit=5)
    assert vacancies == []


async def test_superjob_without_key_returns_nothing():
    adapter = get_adapter("superjob", Settings(superjob_api_key=None))
    assert await adapter.search(VacancyFilter(text="python"), limit=5) == []
