"""Обработчики Telegram-бота AutoResume (раздел 5 ТЗ)."""
from __future__ import annotations

import logging
from datetime import datetime

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.bot.i18n import field_label, normalize_locale, t
from app.bot.states import ProfileEdit, VacancySearch
from app.bot.view import (
    format_applications,
    format_profile,
    format_resume_card,
    format_subscription,
    format_vacancy,
    split_message,
)
from app.config import settings
from app.models import Application, Payment, Resume, User, Vacancy
from app.plans import get_plan
from app.services import limits
from app.services.ai import AIService
from app.services.applications import (
    LimitExceededError,
    list_applications,
    search_vacancies,
    send_application,
    vacancy_data,
)
from app.services.platforms.base import VacancyFilter
from app.services.platforms.hh_oauth import (
    HHOAuthError,
    build_authorize_url,
    fetch_hh_resumes,
    select_hh_resume,
)
from app.services.subscriptions import (
    cancel_subscription,
    confirm_payment,
    create_payment,
    subscription_info,
)
from app.services.users import PROFILE_FIELDS, give_consent, has_consent, log, update_profile

logger = logging.getLogger(__name__)
router = Router(name="autoresume")


# --- Вспомогательные функции -------------------------------------------
async def send_menu(message: Message, user: User, text: str | None = None) -> None:
    locale = user.locale
    await message.answer(
        text or t("menu", locale), reply_markup=kb.main_menu(locale), parse_mode="HTML"
    )


async def _send_long(message: Message, text: str) -> None:
    for chunk in split_message(text):
        await message.answer(chunk, parse_mode=None)


def _validate_field(field: str, value: str, locale: str) -> str | None:
    value = value.strip()
    if field == "email" and value and ("@" not in value or "." not in value.split("@")[-1]):
        return t("invalid_email", locale)
    if field == "desired_salary":
        cleaned = value.replace(" ", "").replace("₽", "").replace("руб", "")
        if cleaned and not cleaned.isdigit():
            return t("invalid_salary", locale)
    if field in ("full_name", "desired_position") and len(value) > 160:
        return t("profile_value_too_long", locale)
    return None


async def _vacancies_for_user(session: AsyncSession, user: User, limit: int = 8) -> list[Vacancy]:
    rows = await session.scalars(
        select(Vacancy).order_by(Vacancy.created_at.desc()).limit(limit)
    )
    return list(rows.all())


async def _generate_and_send(
    message: Message,
    user: User,
    session: AsyncSession,
    vacancy: Vacancy | None = None,
    count: int = 1,
) -> Resume:
    plan = await limits.active_plan(session, user)
    if not plan.multi_resume:
        count = 1
    ai = AIService()
    vacancy_dict = vacancy_data(vacancy) if vacancy else None
    await message.answer(t("resume_generating", user.locale))
    generated = await ai.generate_resumes(
        user.profile_dict(), vacancy_dict, count=count
    )
    resume = Resume(
        user_id=user.id,
        vacancy_id=vacancy.id if vacancy else None,
        title=generated[0].title,
        content=generated[0].content,
        cover_letter=generated[0].cover_letter,
        version=1,
        platform=vacancy.platform if vacancy else None,
        source=generated[0].source,
    )
    session.add(resume)
    await session.flush()
    await log(session, user.id, "resume_generated_bot", {"vacancy_id": vacancy.id if vacancy else None})
    await session.commit()

    match = AIService.match_score(user.profile_dict(), vacancy_dict or {})
    await message.answer(t("resume_ready", user.locale, title=resume.title, match=match))
    await _send_long(message, format_resume_card(resume))
    if resume.cover_letter:
        await message.answer(f"<b>{t('resume_cover', user.locale)}</b>", parse_mode="HTML")
        await _send_long(message, resume.cover_letter)
    if vacancy:
        await message.answer(
            format_vacancy(vacancy, user.locale),
            reply_markup=kb.vacancy_kb(user.locale, vacancy.id),
            parse_mode="HTML",
        )
    return resume


# --- Старт и согласие ---------------------------------------------------
@router.message(CommandStart())
async def cmd_start(message: Message, user: User, state: FSMContext) -> None:
    await state.clear()
    if user.is_blocked:
        await message.answer(t("blocked", user.locale))
        return
    if not has_consent(user):
        await message.answer(
            t("welcome", user.locale, name=message.from_user.first_name if message.from_user else ""),
            parse_mode="HTML",
        )
        await message.answer(
            t("consent_text", user.locale),
            reply_markup=kb.consent_kb(user.locale),
        )
        return
    await message.answer(
        t("welcome", user.locale, name=message.from_user.first_name if message.from_user else ""),
        parse_mode="HTML",
    )
    await send_menu(message, user)


@router.callback_query(F.data == "consent:accept")
async def on_consent_accept(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    give_consent(user)
    await log(session, user.id, "consent_given", {"source": "bot"})
    await session.commit()
    await callback.answer(t("consent_ok", user.locale))
    if callback.message:
        await send_menu(callback.message, user)


@router.callback_query(F.data == "consent:decline")
async def on_consent_decline(callback: CallbackQuery, user: User) -> None:
    await callback.answer()
    if callback.message:
        await callback.message.answer(t("consent_declined", user.locale))


# --- Служебные команды --------------------------------------------------
@router.message(Command("help"))
async def cmd_help(message: Message, user: User) -> None:
    await message.answer(t("help", user.locale), reply_markup=kb.main_menu(user.locale))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, user: User, state: FSMContext) -> None:
    await state.clear()
    await message.answer(t("cancelled", user.locale), reply_markup=kb.main_menu(user.locale))


@router.message(Command("menu"))
async def cmd_menu(message: Message, user: User) -> None:
    await send_menu(message, user)


@router.message(Command("stats"))
async def cmd_stats(message: Message, user: User, session: AsyncSession) -> None:
    if user.role != "admin":
        await message.answer(t("help", user.locale))
        return
    users = await session.scalar(select(func.count()).select_from(User)) or 0
    applications = await session.scalar(select(func.count()).select_from(Application)) or 0
    today = await session.scalar(
        select(func.count())
        .select_from(Application)
        .where(Application.created_at >= datetime.now().replace(hour=0, minute=0, second=0))
    ) or 0
    await message.answer(t("stats", user.locale, users=users, applications=applications, today=today))


@router.message(Command("privacy", "consent"))
async def cmd_privacy(message: Message, user: User) -> None:
    await message.answer(
        t("consent_text", user.locale), reply_markup=kb.consent_kb(user.locale)
    )


# --- Профиль ------------------------------------------------------------
@router.message(Command("profile"))
async def cmd_profile(message: Message, user: User) -> None:
    await message.answer(
        format_profile(user, user.locale), reply_markup=kb.profile_kb(user.locale), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("pf:"))
async def on_profile_field(callback: CallbackQuery, user: User, state: FSMContext) -> None:
    field = (callback.data or "").split(":", 1)[1]
    if field not in PROFILE_FIELDS:
        await callback.answer()
        return
    await state.set_state(ProfileEdit.waiting_value)
    await state.update_data(field=field)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            t("profile_enter_value", user.locale, field=field_label(field, user.locale))
            + "\n"
            + t("profile_phone_hint", user.locale)
        )


@router.message(ProfileEdit.waiting_value)
async def on_profile_value(message: Message, user: User, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    field = data.get("field")
    value = (message.text or "").strip()
    if not field:
        await state.clear()
        return
    error = _validate_field(field, value, user.locale)
    if error:
        await message.answer(error)
        return
    update_profile(user, {field: value})
    await log(session, user.id, "profile_field_updated", {"field": field})
    await session.commit()
    await state.clear()
    await message.answer(t("profile_field_saved", user.locale, field=field_label(field, user.locale)))
    await message.answer(
        format_profile(user, user.locale), reply_markup=kb.profile_kb(user.locale), parse_mode="HTML"
    )


# --- Резюме -------------------------------------------------------------
async def _resume_count(session: AsyncSession, user: User) -> int:
    return await session.scalar(
        select(func.count()).select_from(Resume).where(Resume.user_id == user.id)
    ) or 0


@router.message(Command("resume"))
async def cmd_resume(message: Message, user: User, session: AsyncSession) -> None:
    count = await _resume_count(session, user)
    vacancies = await _vacancies_for_user(session, user, limit=1)
    await message.answer(
        t("resume_menu", user.locale, count=count),
        reply_markup=kb.resume_menu_kb(user.locale, has_vacancy=bool(vacancies)),
    )


@router.callback_query(F.data == "res:new")
async def on_resume_new(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    if not user.profile_complete:
        if callback.message:
            await callback.message.answer(t("profile_incomplete", user.locale))
        return
    if callback.message:
        await _generate_and_send(callback.message, user, session)


@router.callback_query(F.data == "res:under")
async def on_resume_under(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    vacancies = await _vacancies_for_user(session, user)
    if not vacancies:
        if callback.message:
            await callback.message.answer(
                t("vacancy_none", user.locale),
                reply_markup=kb.resume_menu_kb(user.locale, has_vacancy=False),
            )
        return
    if callback.message:
        await callback.message.answer(
            t("resume_choose_vacancy", user.locale),
            reply_markup=kb.vacancy_choice_kb(
                user.locale, [(v.id, v.title) for v in vacancies]
            ),
        )


@router.callback_query(F.data.startswith("rva:"))
async def on_resume_vacancy(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    vacancy_id = int((callback.data or "rva:0").split(":")[1])
    vacancy = await session.get(Vacancy, vacancy_id)
    await callback.answer()
    if vacancy is None or callback.message is None:
        return
    await _generate_and_send(callback.message, user, session, vacancy=vacancy)


@router.callback_query(F.data.startswith("res:v:"))
async def on_resume_for_vacancy(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    vacancy_id = int((callback.data or "res:v:0").split(":")[2])
    vacancy = await session.get(Vacancy, vacancy_id)
    await callback.answer()
    if vacancy is None or callback.message is None:
        return
    await _generate_and_send(callback.message, user, session, vacancy=vacancy)


@router.callback_query(F.data == "res:list")
async def on_resume_list(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    rows = (
        await session.scalars(
            select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc()).limit(3)
        )
    ).all()
    if not rows:
        if callback.message:
            await callback.message.answer(t("resume_none", user.locale))
        return
    for resume in rows:
        if callback.message:
            await _send_long(callback.message, format_resume_card(resume))


# --- Вакансии -----------------------------------------------------------
@router.message(Command("vacancies"))
async def cmd_vacancies(message: Message, user: User, state: FSMContext) -> None:
    await state.set_state(VacancySearch.waiting_query)
    await message.answer(t("vacancy_prompt", user.locale))


@router.message(VacancySearch.waiting_query)
async def on_vacancy_query(message: Message, user: User, state: FSMContext, session: AsyncSession) -> None:
    query = (message.text or "").strip()
    if query.startswith("/"):
        query = ""
    await state.clear()
    flt = VacancyFilter(
        text=query or user.desired_position or "",
        region=user.city,
        salary_min=None,
        limit=10,
    )
    vacancies = await search_vacancies(session, user, flt, limit=10)
    if not vacancies:
        await message.answer(
            t("vacancy_none", user.locale), reply_markup=kb.main_menu(user.locale)
        )
        return
    _VACANCY_QUEUES[message.chat.id] = [v.id for v in vacancies]
    _VACANCY_INDEX[message.chat.id] = 0
    await message.answer(t("vacancy_found", user.locale, count=len(vacancies)))
    await _send_vacancy(message, session, user, 0)


_VACANCY_QUEUES: dict[int, list[int]] = {}
_VACANCY_INDEX: dict[int, int] = {}


async def _send_vacancy(message: Message, session: AsyncSession, user: User, index: int) -> None:
    """Отправляет карточку вакансии из текущей очереди поиска."""
    chat_id = message.chat.id
    queue = _VACANCY_QUEUES.get(chat_id, [])
    if not queue or index >= len(queue):
        return
    _VACANCY_INDEX[chat_id] = index
    vacancy = await session.get(Vacancy, queue[index])
    if vacancy is None:
        return
    more = len(queue) - index - 1
    await message.answer(
        format_vacancy(vacancy, user.locale),
        reply_markup=kb.vacancy_kb(user.locale, vacancy.id, more=max(more, 0)),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "vac:more")
async def on_vacancy_more(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    if callback.message is None:
        return
    index = _VACANCY_INDEX.get(callback.message.chat.id, 0) + 1
    await _send_vacancy(callback.message, session, user, index)


@router.callback_query(F.data.startswith("apply:"))
async def on_apply(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    vacancy_id = int((callback.data or "apply:0").split(":")[1])
    vacancy = await session.get(Vacancy, vacancy_id)
    if vacancy is None:
        await callback.answer()
        return
    await callback.answer(t("resume_generating", user.locale))
    try:
        outcome = await send_application(session, user, vacancy)
    except LimitExceededError as exc:
        status_ = exc.status
        if callback.message:
            await callback.message.answer(
                t("limit_reached", user.locale, used=status_.used, limit=status_.limit),
                reply_markup=kb.back_kb(user.locale, "menu:subscription"),
            )
        return

    limit_status = outcome.limit
    if callback.message is None:
        return
    if outcome.status == "sent":
        await callback.message.answer(
            t(
                "apply_sent",
                user.locale,
                title=vacancy.title,
                remaining=limit_status.remaining,
                limit=limit_status.limit,
            ),
            reply_markup=kb.main_menu(user.locale),
        )
    elif outcome.status == "manual":
        await callback.message.answer(
            t("apply_manual", user.locale, letter=outcome.application.message or ""),
            reply_markup=kb.main_menu(user.locale),
        )
    else:
        await callback.message.answer(
            t("apply_failed", user.locale, error=outcome.application.error or "—"),
            reply_markup=kb.main_menu(user.locale),
        )


# --- Отклики ------------------------------------------------------------
@router.message(Command("applications"))
async def cmd_applications(message: Message, user: User, session: AsyncSession) -> None:
    rows = await list_applications(session, user, limit=10)
    if not rows:
        await message.answer(t("applications_none", user.locale))
        return
    pairs: list[tuple[Application, Vacancy | None]] = []
    for row in rows:
        pairs.append((row, await session.get(Vacancy, row.vacancy_id)))
    await message.answer(
        format_applications(pairs, user.locale), parse_mode="HTML"
    )


# --- Подписка и оплата --------------------------------------------------
@router.message(Command("subscription"))
async def cmd_subscription(message: Message, user: User, session: AsyncSession) -> None:
    info = await subscription_info(session, user)
    plan = get_plan(info["plan"])
    await message.answer(
        format_subscription(info, plan, user.locale),
        reply_markup=kb.plans_kb(user.locale),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("plan:"))
async def on_plan(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    code = (callback.data or "plan:free").split(":")[1]
    await callback.answer()
    if callback.message is None:
        return
    if code == "cancel":
        await cancel_subscription(session, user)
        await callback.message.answer("Автопродление отключено.")
        return
    plan = get_plan(code)
    if not plan.is_paid:
        await callback.message.answer(
            t("subscription_features", user.locale, features=plan.features_ru)
        )
        return
    if not settings.telegram_payment_token:
        payment = await create_payment(session, user, plan, provider="telegram")
        await callback.message.answer(
            t("subscription_paid_unavailable", user.locale)
            + f"\n\n№ платежа: <code>{payment.id}</code>",
            parse_mode="HTML",
        )
        return
    payment = await create_payment(session, user, plan, provider="telegram")
    await callback.message.answer_invoice(
        title=f"AutoResume {plan.title_ru}",
        description=plan.features_ru,
        payload=str(payment.id),
        provider_token=settings.telegram_payment_token,
        currency=settings.currency,
        prices=[LabeledPrice(label=plan.title_ru, amount=plan.price_rub * 100)],
    )


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(message: Message, user: User, session: AsyncSession) -> None:
    payment_info = message.successful_payment
    payment = await session.get(Payment, int(payment_info.invoice_payload))
    if payment is None or payment.user_id != user.id:
        await message.answer(t("error", user.locale))
        return
    payment.external_id = payment_info.telegram_payment_charge_id
    await confirm_payment(session, payment)
    await message.answer(
        t("subscription_activated", user.locale, plan=payment.plan), reply_markup=kb.main_menu(user.locale)
    )


# --- Настройки ----------------------------------------------------------
@router.message(Command("settings"))
async def cmd_settings(message: Message, user: User) -> None:
    await message.answer(
        t("settings_title", user.locale)
        + "\n"
        + t("settings_language", user.locale, lang=user.locale.upper())
        + "\n"
        + t(
            "settings_autoapply",
            user.locale,
            state=t("settings_on" if user.autoapply_enabled else "settings_off", user.locale),
        )
        + "\n"
        + t("settings_interval", user.locale, minutes=user.autoapply_interval_minutes),
        reply_markup=kb.settings_kb(user.locale, user.autoapply_enabled, user.autoapply_interval_minutes),
    )


@router.callback_query(F.data.startswith("set:"))
async def on_settings(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    parts = (callback.data or "set:noop").split(":")
    action = parts[1] if len(parts) > 1 else "noop"
    await callback.answer()
    if action == "noop":
        return
    if action == "lang" and len(parts) > 2:
        user.locale = normalize_locale(parts[2])
        await session.commit()
        if callback.message:
            await callback.message.answer(
                t("settings_lang_changed", user.locale), reply_markup=kb.main_menu(user.locale)
            )
        return
    if action == "auto":
        sub = parts[2] if len(parts) > 2 else "toggle"
        message_text = ""
        if sub == "toggle":
            if not user.profile_complete and not user.autoapply_enabled:
                if callback.message:
                    await callback.message.answer(t("settings_autoapply_need_profile", user.locale))
                return
            user.autoapply_enabled = not user.autoapply_enabled
            message_text = t(
                "settings_autoapply_on" if user.autoapply_enabled else "settings_autoapply_off",
                user.locale,
                minutes=user.autoapply_interval_minutes,
            )
        elif sub == "plus":
            user.autoapply_interval_minutes = min(user.autoapply_interval_minutes + 15, 1440)
            message_text = t("settings_interval", user.locale, minutes=user.autoapply_interval_minutes)
        elif sub == "minus":
            user.autoapply_interval_minutes = max(user.autoapply_interval_minutes - 15, 15)
            message_text = t("settings_interval", user.locale, minutes=user.autoapply_interval_minutes)
        await log(session, user.id, "settings_updated", {"autoapply": user.autoapply_enabled})
        await session.commit()
        if callback.message and message_text:
            await callback.message.answer(
                message_text,
                reply_markup=kb.settings_kb(
                    user.locale, user.autoapply_enabled, user.autoapply_interval_minutes
                ),
            )


# --- Ответ работодателю -------------------------------------------------
@router.message(Command("reply"))
async def cmd_reply(message: Message, user: User) -> None:
    text = (message.text or "").removeprefix("/reply").strip()
    if not text:
        await message.answer(t("reply_prompt", user.locale))
        return
    suggestions = await AIService().suggest_replies(user.profile_dict(), text)
    body = "\n\n".join(f"{index}. {item}" for index, item in enumerate(suggestions, start=1))
    await message.answer(f"<b>{t('reply_variants', user.locale)}</b>\n\n{body}", parse_mode="HTML")


# --- Меню (кнопки и колбэки) -------------------------------------------
@router.callback_query(F.data == "menu:main")
async def on_menu_main(callback: CallbackQuery, user: User) -> None:
    await callback.answer()
    if callback.message:
        await send_menu(callback.message, user)


@router.callback_query(F.data == "menu:subscription")
async def on_menu_subscription(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    info = await subscription_info(session, user)
    if callback.message:
        await callback.message.answer(
            format_subscription(info, get_plan(info["plan"]), user.locale),
            reply_markup=kb.plans_kb(user.locale),
        )


@router.callback_query(F.data == "menu:resume")
async def on_menu_resume(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    if callback.message:
        count = await _resume_count(session, user)
        await callback.message.answer(
            t("resume_menu", user.locale, count=count),
            reply_markup=kb.resume_menu_kb(user.locale),
        )


# --- Площадки -----------------------------------------------------------
async def _hh_account(session: AsyncSession, user: User):
    from app.models import PlatformAccount

    return await session.scalar(
        select(PlatformAccount).where(
            PlatformAccount.user_id == user.id, PlatformAccount.platform == "hh"
        )
    )


async def _send_platforms_menu(message: Message, user: User, session: AsyncSession) -> None:
    account = await _hh_account(session, user)
    hh_url = None
    if settings.hh_client_id and settings.hh_client_secret:
        try:
            hh_url = build_authorize_url(user.id)
        except HHOAuthError:
            hh_url = None
    status_key = "platforms_status_connected" if account else "platforms_status_not_connected"
    if account is not None:
        resume = (account.meta or {}).get("hh_resume_title") or t(
            "platforms_resume_none", user.locale
        )
    else:
        resume = t("platforms_resume_none", user.locale)
    await message.answer(
        t("platforms_menu", user.locale)
        + "\n\n"
        + t("platforms_hh_status", user.locale, status=t(status_key, user.locale), resume=resume),
        reply_markup=kb.platforms_kb(
            user.locale,
            hh_url=hh_url,
            hh_connected=account is not None,
            hh_has_resume=bool((account.meta or {}).get("hh_resume_id")) if account else False,
        ),
    )


async def cmd_platforms(message: Message, user: User, session: AsyncSession) -> None:
    await _send_platforms_menu(message, user, session)


@router.callback_query(F.data == "menu:platforms")
async def on_menu_platforms(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    if callback.message:
        await _send_platforms_menu(callback.message, user, session)


@router.callback_query(F.data == "platform:disconnect:hh")
async def on_platform_disconnect_hh(
    callback: CallbackQuery, user: User, session: AsyncSession
) -> None:
    await callback.answer()
    from sqlalchemy import delete as sa_delete
    from app.models import PlatformAccount

    await session.execute(
        sa_delete(PlatformAccount).where(
            PlatformAccount.user_id == user.id,
            PlatformAccount.platform == "hh",
        )
    )
    await log(session, user.id, "platform_disconnected", {"platform": "hh"})
    await session.commit()
    if callback.message:
        await callback.message.answer(t("platforms_disconnected", user.locale))


@router.callback_query(F.data == "hh:resumes")
async def on_hh_resumes(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    account = await _hh_account(session, user)
    if callback.message is None:
        return
    if account is None:
        await callback.message.answer(t("platforms_hh_expired", user.locale))
        return
    try:
        resumes = await fetch_hh_resumes(session, account)
        await session.commit()
    except HHOAuthError as exc:
        await callback.message.answer(t("platforms_hh_resumes_error", user.locale, error=str(exc)))
        return
    if not resumes:
        await callback.message.answer(
            t("platforms_hh_resumes_error", user.locale, error="empty list")
        )
        return
    current_id = (account.meta or {}).get("hh_resume_id")
    rows = [
        (str(item.get("id")), str(item.get("title") or item.get("name") or item.get("id")))
        for item in resumes
    ]
    await callback.message.answer(
        t("platforms_hh_resumes_list", user.locale),
        reply_markup=kb.hh_resumes_kb(user.locale, rows, current_id),
    )


@router.callback_query(F.data.startswith("hhr:"))
async def on_hh_resume_pick(callback: CallbackQuery, user: User, session: AsyncSession) -> None:
    await callback.answer()
    resume_id = (callback.data or "").split(":", 1)[1]
    account = await _hh_account(session, user)
    if callback.message is None:
        return
    if account is None:
        await callback.message.answer(t("platforms_hh_expired", user.locale))
        return
    try:
        selected = await select_hh_resume(session, account, resume_id)
        await session.commit()
    except HHOAuthError as exc:
        await callback.message.answer(
            t("platforms_hh_resumes_error", user.locale, error=str(exc))
        )
        return
    title = str(selected.get("title") or selected.get("name") or resume_id)
    await callback.message.answer(t("platforms_hh_resume_selected", user.locale, title=title))


@router.message()
async def on_any_message(
    message: Message, user: User, session: AsyncSession, state: FSMContext
) -> None:
    action = kb.menu_actions().get((message.text or "").strip())
    if action == "profile":
        await cmd_profile(message, user)
        return
    if action == "resume":
        await cmd_resume(message, user, session)
        return
    if action == "vacancies":
        await state.set_state(VacancySearch.waiting_query)
        await message.answer(t("vacancy_prompt", user.locale))
        return
    if action == "applications":
        await cmd_applications(message, user, session)
        return
    if action == "subscription":
        await cmd_subscription(message, user, session)
        return
    if action == "settings":
        await cmd_settings(message, user)
        return
    if action == "platforms":
        await cmd_platforms(message, user, session)
        return
    if action == "help":
        await cmd_help(message, user)
        return
    await message.answer(t("unknown", user.locale), reply_markup=kb.main_menu(user.locale))
