"""Форматирование текстов для бота."""
from __future__ import annotations

from html import escape

from app.bot.i18n import t
from app.models import Application, Resume, User, Vacancy
from app.plans import Plan

MAX_LEN = 4000


def split_message(text: str, limit: int = MAX_LEN) -> list[str]:
    """Разбивает длинный текст на части по границам строк/слов."""
    text = text.strip()
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    start = 0
    while len(text) - start > limit:
        end = start + limit
        cut = text.rfind("\n", start, end)
        if cut <= start:
            cut = text.rfind(" ", start, end)
        if cut <= start:
            cut = end
        chunk = text[start:cut].strip()
        if chunk:
            parts.append(chunk)
        start = cut
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def format_profile(user: User, locale: str | None = None) -> str:
    empty = t("profile_empty", locale)
    lines = [f"<b>{t('profile_title', locale)}</b>", ""]
    rows = (
        ("full_name", user.full_name),
        ("email", user.email),
        ("phone", user.phone),
        ("city", user.city),
        ("desired_position", user.desired_position),
        ("skills", user.skills),
        ("experience", user.experience),
        ("education", user.education),
        ("languages", user.languages),
        ("portfolio", user.portfolio),
    )
    from app.bot.i18n import field_label

    for field, value in rows:
        lines.append(f"<b>{field_label(field, locale)}:</b> {escape(value) if value else empty}")
    if user.desired_salary:
        lines.append(t("profile_salary", locale, salary=user.desired_salary))
    return "\n".join(lines)


def format_vacancy(vacancy: Vacancy, locale: str | None = None) -> str:
    salary = (
        f"{vacancy.salary} {vacancy.currency}"
        if vacancy.salary
        else t("vacancy_salary_na", locale)
    )
    from app.services.platforms import PLATFORM_TITLES

    return t(
        "vacancy_card",
        locale,
        title=escape(vacancy.title),
        company=escape(vacancy.company) if vacancy.company else "—",
        salary=escape(salary),
        region=escape(vacancy.region) if vacancy.region else "—",
        schedule=escape(vacancy.schedule or vacancy.employment) if (vacancy.schedule or vacancy.employment) else "—",
        platform=escape(PLATFORM_TITLES.get(vacancy.platform, vacancy.platform)),
        url=escape(vacancy.url) if vacancy.url else "",
    )


STATUS_ICONS = {
    "sent": "✅",
    "manual": "📝",
    "failed": "⚠️",
    "viewed": "👀",
    "invited": "🎉",
    "rejected": "🚫",
    "queued": "⏳",
}


def format_applications(items: list[tuple[Application, Vacancy | None]], locale: str | None = None) -> str:
    lines = [f"<b>{t('applications_title', locale)}</b>", ""]
    for application, vacancy in items:
        date = application.created_at.strftime("%d.%m") if application.created_at else "—"
        lines.append(
            t(
                "application_line",
                locale,
                icon=STATUS_ICONS.get(application.status, "•"),
                title=escape((vacancy.title if vacancy else f"#{application.vacancy_id}")[:60]),
                company=escape(vacancy.company) if vacancy and vacancy.company else "—",
                date=date,
            )
            + f" — {t('status_' + application.status, locale)}"
        )
    return "\n".join(lines)


def format_subscription(info: dict, plan: Plan, locale: str | None = None) -> str:
    price = "бесплатно" if plan.price_rub == 0 else f"{plan.price_rub} ₽/мес"
    lines = [
        f"<b>{t('subscription_title', locale, plan=plan.title_ru, price=price)}</b>",
        t(
            "subscription_limits",
            locale,
            used=info["used_today"],
            limit=info["daily_limit"],
            remaining=info["remaining_today"],
        ),
        t("subscription_features", locale, features=plan.features_ru),
    ]
    if info.get("expires_at"):
        lines.append(t("subscription_expires", locale, date=info["expires_at"][:10]))
    return "\n".join(lines)


def format_resume_card(resume: Resume) -> str:
    header = f"<b>{resume.title}</b>"
    return f"{header}\n\n{resume.content}"
