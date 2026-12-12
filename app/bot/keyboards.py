"""Клавиатуры бота."""
from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from app.bot.i18n import DEFAULT_LOCALE, SUPPORTED, STRINGS, field_label, t
from app.services.users import PROFILE_FIELDS

MENU_KEYS = (
    ("profile", "menu_profile"),
    ("resume", "menu_resume"),
    ("vacancies", "menu_vacancies"),
    ("applications", "menu_applications"),
    ("subscription", "menu_subscription"),
    ("settings", "menu_settings"),
    ("platforms", "menu_platforms"),
    ("help", "menu_help"),
)


def consent_kb(locale: str | None = None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t("consent_accept", locale), callback_data="consent:accept"),
                InlineKeyboardButton(text=t("consent_decline", locale), callback_data="consent:decline"),
            ]
        ]
    )


def main_menu(locale: str | None = None) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    row: list[KeyboardButton] = []
    for _action, key in MENU_KEYS:
        row.append(KeyboardButton(text=t(key, locale)))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def menu_actions() -> dict[str, str]:
    """Сопоставление текста кнопок (на любом языке) с действиями меню."""
    mapping: dict[str, str] = {}
    for action, key in MENU_KEYS:
        for locale in SUPPORTED:
            mapping[STRINGS[locale][key]] = action
    return mapping


def profile_kb(locale: str | None = None) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for field in PROFILE_FIELDS:
        row.append(InlineKeyboardButton(text=field_label(field, locale), callback_data=f"pf:{field}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text=t("back", locale), callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def resume_menu_kb(locale: str | None = None, has_vacancy: bool = True) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=t("resume_generate_new", locale), callback_data="res:new")],
        [InlineKeyboardButton(text=t("resume_list", locale), callback_data="res:list")],
    ]
    if has_vacancy:
        rows.insert(
            0,
            [InlineKeyboardButton(text=t("resume_generate_under", locale), callback_data="res:under")],
        )
    rows.append([InlineKeyboardButton(text=t("back", locale), callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def vacancy_kb(
    locale: str | None, vacancy_id: int, *, more: int = 0
) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=t("vacancy_apply", locale), callback_data=f"apply:{vacancy_id}")],
        [InlineKeyboardButton(text="📄 Резюме под вакансию", callback_data=f"res:v:{vacancy_id}")],
    ]
    if more:
        rows.append(
            [InlineKeyboardButton(text=t("vacancy_more", locale, count=more), callback_data="vac:more")]
        )
    rows.append([InlineKeyboardButton(text=t("back", locale), callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def vacancy_choice_kb(locale: str | None, vacancies: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=title[:60], callback_data=f"rva:{vacancy_id}")]
        for vacancy_id, title in vacancies[:8]
    ]
    rows.append([InlineKeyboardButton(text=t("back", locale), callback_data="menu:resume")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def plans_kb(locale: str | None = None) -> InlineKeyboardMarkup:
    from app.plans import PLAN_ORDER, get_plan

    rows = []
    for code in PLAN_ORDER:
        plan = get_plan(code)
        label = f"{plan.title_ru} — {plan.price_rub} ₽/мес" if plan.is_paid else f"{plan.title_ru} — бесплатно"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"plan:{code}")])
    rows.append([InlineKeyboardButton(text="↩️ Отменить автопродление", callback_data="plan:cancel")])
    rows.append([InlineKeyboardButton(text=t("back", locale), callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def settings_kb(
    locale: str | None = None, autoapply: bool = False, interval: int = 60
) -> InlineKeyboardMarkup:
    other_locale = "en" if (locale or DEFAULT_LOCALE) == "ru" else "ru"
    rows = [
        [InlineKeyboardButton(text=f"🌐 {other_locale.upper()}", callback_data=f"set:lang:{other_locale}")],
        [
            InlineKeyboardButton(
                text=("🔕 Выключить автоотправку" if autoapply else "🔔 Включить автоотправку"),
                callback_data="set:auto:toggle",
            )
        ],
        [
            InlineKeyboardButton(text="− 15 мин", callback_data="set:auto:minus"),
            InlineKeyboardButton(text=f"{interval} мин", callback_data="set:noop"),
            InlineKeyboardButton(text="+ 15 мин", callback_data="set:auto:plus"),
        ],
        [InlineKeyboardButton(text=t("menu_platforms", locale), callback_data="menu:platforms")],
        [InlineKeyboardButton(text=t("back", locale), callback_data="menu:main")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def platforms_kb(
    locale: str | None = None,
    *,
    hh_url: str | None = None,
    hh_connected: bool = False,
    hh_has_resume: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if hh_url:
        label = t("platforms_reconnect_hh" if hh_connected else "platforms_connect_hh", locale)
        rows.append([InlineKeyboardButton(text=label, url=hh_url)])
    if hh_connected:
        rows.append(
            [InlineKeyboardButton(text=t("platforms_hh_resumes", locale), callback_data="hh:resumes")]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=t("platforms_disconnect_hh", locale),
                    callback_data="platform:disconnect:hh",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text=t("back", locale), callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def hh_resumes_kb(
    locale: str | None, resumes: list[tuple[str, str]], current_id: str | None = None
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for resume_id, title in resumes[:10]:
        mark = "✅ " if current_id and str(current_id) == str(resume_id) else ""
        rows.append(
            [
                InlineKeyboardButton(
                    text=(mark + title)[:60], callback_data=f"hhr:{resume_id}"
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text=t("platforms_back", locale), callback_data="menu:platforms")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_kb(locale: str | None = None, target: str = "menu:main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t("back", locale), callback_data=target)]]
    )
