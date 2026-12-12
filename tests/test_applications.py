"""Сквозной сценарий откликов: поиск → отклик → лимиты → история."""
from __future__ import annotations

from app.models import Application, User, Vacancy
from app.services import limits
from app.services.applications import (
    LimitExceededError,
    list_applications,
    search_vacancies,
    send_application,
)
from app.services.platforms.base import VacancyFilter


async def _user(session, telegram_id: int = 42) -> User:
    user = User(
        telegram_id=telegram_id,
        full_name="Пётр Иванов",
        desired_position="Backend-разработчик",
        email="petr@example.com",
        skills="Python, FastAPI, PostgreSQL",
        experience="5 лет коммерческой разработки на Python",
    )
    session.add(user)
    await session.commit()
    return user


async def test_search_stores_vacancies_without_duplicates(session):
    user = await _user(session)
    first = await search_vacancies(session, user, VacancyFilter(text="", limit=5))
    second = await search_vacancies(session, user, VacancyFilter(text="", limit=5))
    assert len(first) == 5
    assert [v.id for v in first] == [v.id for v in second]
    total = (await session.execute(Vacancy.__table__.select())).all()
    assert len(total) == 5


async def test_send_application_marks_sent_and_consumes_limit(session):
    user = await _user(session)
    vacancies = await search_vacancies(session, user, VacancyFilter(text="python", limit=2))
    outcome = await send_application(session, user, vacancies[0])
    assert outcome.status == "sent"
    assert outcome.application.sent_at is not None
    assert outcome.limit.used == 1
    assert outcome.application.message  # сопроводительное письмо сохранено


async def test_manual_platform_does_not_consume_limit(session):
    user = await _user(session, telegram_id=43)
    vacancies = await search_vacancies(session, user, VacancyFilter(text="", limit=1))
    vacancy = vacancies[0]
    vacancy.platform = "superjob"
    await session.commit()
    outcome = await send_application(session, user, vacancy)
    assert outcome.status == "manual"
    assert outcome.limit.used == 0
    assert "письмо" in (outcome.application.message or "").lower() or outcome.application.message


async def test_limit_exceeded_raises(session):
    user = await _user(session, telegram_id=44)
    vacancies = await search_vacancies(session, user, VacancyFilter(text="", limit=6))
    for index in range(5):
        await send_application(session, user, vacancies[index])
    status = await limits.get_status(session, user)
    assert status.exhausted
    try:
        await send_application(session, user, vacancies[5])
    except LimitExceededError as exc:
        assert exc.status.used == 5
    else:  # pragma: no cover
        raise AssertionError("limit was not enforced")


async def test_history_is_newest_first(session):
    user = await _user(session, telegram_id=45)
    vacancies = await search_vacancies(session, user, VacancyFilter(text="", limit=3))
    for vacancy in vacancies:
        await send_application(session, user, vacancy)
    history = await list_applications(session, user, limit=10)
    assert len(history) == 3
    assert all(isinstance(item, Application) for item in history)
    assert history[0].created_at >= history[-1].created_at
