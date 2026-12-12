"""Бот: сценарии /start, согласие, профиль, резюме, вакансии, отклики, подписка."""
from __future__ import annotations

from app.bot import handlers
from app.bot.handlers import (
    _validate_field,
    cmd_applications,
    cmd_help,
    cmd_profile,
    cmd_resume,
    cmd_settings,
    cmd_start,
    cmd_subscription,
    on_apply,
    on_consent_accept,
    on_menu_main,
    on_profile_field,
    on_profile_value,
    on_vacancy_query,
)
from app.bot.keyboards import consent_kb, main_menu, menu_actions, plans_kb, settings_kb
from app.bot.states import ProfileEdit, VacancySearch
from app.bot.view import (
    format_applications,
    format_profile,
    format_subscription,
    format_vacancy,
    split_message,
)
from app.models import User, Vacancy
from app.plans import get_plan
from app.services import limits
from app.services.applications import search_vacancies
from app.services.platforms.base import VacancyFilter
from tests.botkit import make_bot, make_callback, make_message, make_state


async def _db_user(session, *, with_consent: bool = True) -> User:
    from datetime import datetime, timezone

    user = User(
        telegram_id=770077,
        full_name="Тестовый Пользователь",
        desired_position="Python-разработчик",
        email="test@example.com",
        skills="Python, FastAPI",
        locale="ru",
    )
    if with_consent:
        user.consent_at = datetime.now(timezone.utc)
    session.add(user)
    await session.commit()
    return user


async def test_start_without_consent_asks_for_consent(session):
    bot, sent = make_bot()
    user = await _db_user(session, with_consent=False)
    message = make_message(bot, "/start")
    await cmd_start(message, user, make_state())
    assert any("согласие" in text.lower() for text in sent.texts)
    assert sent.sent[-1].markup is not None


async def test_consent_accept_grants_access_and_shows_menu(session):
    bot, sent = make_bot()
    user = await _db_user(session, with_consent=False)
    message = make_message(bot)
    callback = make_callback(bot, message, "consent:accept")
    await on_consent_accept(callback, user, session)
    assert user.consent_at is not None
    assert sent.sent[-1].markup is not None


async def test_start_after_consent_shows_menu(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    await cmd_start(make_message(bot, "/start"), user, make_state())
    last = sent.sent[-1]
    assert last.markup is not None
    labels = [button.text for row in last.markup.keyboard for button in row]
    assert "👤 Профиль" in labels


async def test_menu_matches_both_locales():
    mapping = menu_actions()
    assert mapping["👤 Профиль"] == "profile"
    assert mapping["👤 Profile"] == "profile"
    assert mapping["📄 Resume"] == "resume"


async def test_profile_view_lists_fields(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    await cmd_profile(make_message(bot, "/profile"), user)
    assert "Тестовый Пользователь" in sent.texts[-1]
    assert "Python" in sent.texts[-1]


async def test_profile_field_edit_flow(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    state = make_state()
    message = make_message(bot)
    await on_profile_field(make_callback(bot, message, "pf:city"), user, state)
    assert await state.get_state() == ProfileEdit.waiting_value.state

    await on_profile_value(make_message(bot, "Казань"), user, state, session)
    assert user.city == "Казань"
    assert await state.get_state() is None
    assert any("Сохранено" in text for text in sent.texts)


async def test_profile_rejects_invalid_email(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    state = make_state()
    await on_profile_field(make_callback(bot, make_message(bot), "pf:email"), user, state)
    await on_profile_value(make_message(bot, "not-an-email"), user, state, session)
    assert user.email == "test@example.com"
    assert any("e-mail" in text.lower() for text in sent.texts)


def test_field_validation_rules():
    assert _validate_field("email", "a@b.ru", "ru") is None
    assert _validate_field("email", "a@b", "ru") is not None
    assert _validate_field("desired_salary", "150000", "ru") is None
    assert _validate_field("desired_salary", "много", "ru") is not None
    assert _validate_field("full_name", "я" * 200, "ru") is not None


async def test_resume_command_shows_menu(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    await cmd_resume(make_message(bot, "/resume"), user, session)
    assert any("Резюме" in text for text in sent.texts)
    assert sent.sent[-1].markup is not None


async def test_vacancy_search_and_apply(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    state = make_state()
    await on_vacancy_query(make_message(bot, "python"), user, state, session)
    assert any("Нашёл" in text for text in sent.texts)
    card = sent.sent[-1]
    assert card.markup is not None
    apply_buttons = [
        button for row in card.markup.inline_keyboard for button in row if button.callback_data.startswith("apply:")
    ]
    assert apply_buttons

    vacancy_id = int(apply_buttons[0].callback_data.split(":")[1])
    callback = make_callback(bot, sent.sent[-1] and make_message(bot), apply_buttons[0].callback_data)
    await on_apply(callback, user, session)
    assert any("Отклик отправлен" in text for text in sent.texts)
    status = await limits.get_status(session, user)
    assert status.used == 1
    stored = await session.get(Vacancy, vacancy_id)
    assert stored is not None


async def test_applications_and_subscription_views(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    vacancies = await search_vacancies(session, user, VacancyFilter(text="", limit=1))
    from app.services.applications import send_application

    await send_application(session, user, vacancies[0])

    await cmd_applications(make_message(bot, "/applications"), user, session)
    assert "Отклики" in sent.texts[-1] or "отклик" in sent.texts[-1].lower()

    await cmd_subscription(make_message(bot, "/subscription"), user, session)
    assert "Free" in sent.texts[-1]
    assert "5" in sent.texts[-1]


async def test_settings_and_help(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    await cmd_settings(make_message(bot, "/settings"), user)
    assert "Настройки" in sent.texts[-1]
    await cmd_help(make_message(bot, "/help"), user)
    assert "/vacancies" in sent.texts[-1]


async def test_main_menu_callback(session):
    bot, sent = make_bot()
    user = await _db_user(session)
    await on_menu_main(make_callback(bot, make_message(bot), "menu:main"), user)
    assert sent.sent[-1].markup is not None


def test_split_message_respects_limit():
    text = "\n".join(f"Строка {index} " + "x" * 80 for index in range(200))
    parts = split_message(text, limit=1000)
    assert len(parts) > 1
    assert all(len(part) <= 1000 for part in parts)
    assert "".join("".join(part.split()) for part in parts) == "".join(text.split())


def test_view_escapes_html():
    vacancy = Vacancy(
        platform="demo",
        external_id="x",
        title="Python <script>alert(1)</script>",
        company="ООО & Ко",
        salary=100000,
    )
    rendered = format_vacancy(vacancy, "ru")
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered


async def test_keyboards_have_expected_buttons():
    menu = main_menu("ru")
    labels = [button.text for row in menu.keyboard for button in row]
    assert labels == [
        "👤 Профиль",
        "📄 Резюме",
        "🔎 Вакансии",
        "📊 Отклики",
        "💳 Подписка",
        "⚙️ Настройки",
        "🔗 Площадки",
        "❓ Помощь",
    ]
    assert all(len(row) == 2 for row in menu.keyboard)

    consent = consent_kb("ru")
    assert [b.callback_data for b in consent.inline_keyboard[0]] == ["consent:accept", "consent:decline"]

    plans = plans_kb("ru")
    callbacks = [b.callback_data for row in plans.inline_keyboard for b in row]
    assert "plan:pro" in callbacks and "plan:free" in callbacks

    settings = settings_kb("ru", autoapply=False, interval=60)
    callbacks = [b.callback_data for row in settings.inline_keyboard for b in row]
    assert "set:lang:en" in callbacks
    assert "set:auto:toggle" in callbacks
