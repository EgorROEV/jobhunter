"""Демо-площадка: локальные вакансии, работа без сети и ключей."""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

from app.services.platforms.base import (
    ApplyResult,
    PlatformAdapter,
    VacancyData,
    VacancyFilter,
)

_FIXTURES: list[dict] = [
    {
        "external_id": "demo-python-001",
        "title": "Python-разработчик (FastAPI)",
        "company": "Северный Код",
        "salary": 220_000,
        "region": "Москва",
        "employment": "Полная занятость",
        "schedule": "Удалённая работа",
        "description": (
            "Проектируем сервисы на Python, FastAPI, PostgreSQL, Docker, Redis. "
            "Ожидаем опыт с асинхронным кодом, pytest и CI. Работа в распределённой команде, "
            "гибкий график, ДМС."
        ),
    },
    {
        "external_id": "demo-backend-002",
        "title": "Backend-инженер (Python, микросервисы)",
        "company": "ТехноПолис",
        "salary": 260_000,
        "region": "Санкт-Петербург",
        "employment": "Полная занятость",
        "schedule": "Гибкий график",
        "description": (
            "Микросервисы на Python, интеграции по REST и gRPC, PostgreSQL, Kafka, Kubernetes. "
            "Нужны навыки проектирования API, опыт с SQL и очередями."
        ),
    },
    {
        "external_id": "demo-data-003",
        "title": "Аналитик данных (SQL, Python)",
        "company": "Аналитика Плюс",
        "salary": 180_000,
        "region": "Удалённо",
        "employment": "Полная занятость",
        "schedule": "Удалённая работа",
        "description": (
            "Строим отчётность и продуктовые метрики: SQL, Python, Pandas, ClickHouse, "
            "дашборды. Важны аккуратность и умение объяснять выводы."
        ),
    },
    {
        "external_id": "demo-qa-004",
        "title": "QA-инженер (автотесты)",
        "company": "Контроль Качества",
        "salary": 150_000,
        "region": "Казань",
        "employment": "Полная занятость",
        "schedule": "Офис",
        "description": (
            "Автотесты на Python, pytest, Playwright, API-тестирование, CI на GitHub Actions. "
            "Работа с product-командой по требованиям и релизам."
        ),
    },
    {
        "external_id": "demo-ml-005",
        "title": "ML-инженер (LLM, RAG)",
        "company": "НейроЛаб",
        "salary": 300_000,
        "region": "Москва",
        "employment": "Полная занятость",
        "schedule": "Удалённая работа",
        "description": (
            "Разработка LLM-продуктов: RAG, эмбеддинги, векторные базы, оценка качества "
            "моделей, Python, PyTorch, LangChain, MLOps."
        ),
    },
    {
        "external_id": "demo-pm-006",
        "title": "Продакт-менеджер (B2B SaaS)",
        "company": "Облачный Сервис",
        "salary": 250_000,
        "region": "Москва",
        "employment": "Полная занятость",
        "schedule": "Гибкий график",
        "description": (
            "Отвечаете за развитие B2B SaaS: исследования, метрики, роадмап, аналитика, "
            "работа с разработкой и продажами."
        ),
    },
    {
        "external_id": "demo-front-007",
        "title": "Frontend-разработчик (React)",
        "company": "Вебмастер",
        "salary": 200_000,
        "region": "Новосибирск",
        "employment": "Полная занятость",
        "schedule": "Удалённая работа",
        "description": (
            "React, TypeScript, Next.js, Tailwind, тесты на Playwright. Продуктовая команда, "
            "дизайн-система, доступность интерфейсов."
        ),
    },
    {
        "external_id": "demo-devops-008",
        "title": "DevOps-инженер",
        "company": "Инфраструктурный Дом",
        "salary": 280_000,
        "region": "Удалённо",
        "employment": "Полная занятость",
        "schedule": "Сменный график",
        "description": (
            "Kubernetes, Terraform, CI/CD, мониторинг Prometheus и Grafana, безопасность "
            "инфраструктуры, SRE-практики."
        ),
    },
]


class DemoAdapter(PlatformAdapter):
    name = "demo"
    title = "Демо-площадка"
    supports_auto_apply = True
    requires_auth = False

    def __init__(self, settings, client=None, platform_name: str = "demo"):
        super().__init__(settings, client)
        self.platform = platform_name

    async def search(self, flt: VacancyFilter, limit: int = 20) -> list[VacancyData]:
        now = datetime.now(timezone.utc)
        items: list[VacancyData] = []
        for index, fixture in enumerate(_FIXTURES):
            vacancy = VacancyData(
                platform=self.platform,
                published_at=now - timedelta(hours=3 * index + 1),
                url=f"https://example.local/vacancies/{fixture['external_id']}",
                raw=dict(fixture),
                **{k: v for k, v in fixture.items() if k != "external_id"},
                external_id=fixture["external_id"],
            )
            if flt.matches(vacancy):
                items.append(vacancy)
        return items[: min(limit, flt.limit)]

    async def apply(
        self,
        access_token: str | None,
        vacancy: VacancyData,
        resume_text: str,
        cover_letter: str | None,
    ) -> ApplyResult:
        digest = hashlib.sha1(
            f"{vacancy.external_id}:{resume_text[:200]}:{cover_letter or ''}".encode()
        ).hexdigest()[:10]
        return ApplyResult(
            ok=True,
            status="sent",
            external_id=f"demo-{digest}",
            message="Демо-отклик отправлен",
        )
