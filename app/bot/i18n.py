"""Локализация бота: русский и английский (раздел 5.9 ТЗ)."""
from __future__ import annotations

DEFAULT_LOCALE = "ru"
SUPPORTED = ("ru", "en")

STRINGS: dict[str, dict[str, str]] = {
    "ru": {
        "welcome": (
            "Привет, {name}! Я AutoResume — помогаю искать работу: собираю профиль, "
            "генерирую резюме под конкретную вакансию и отправляю отклики на hh.ru, "
            "SuperJob и «Работа России»."
        ),
        "consent_text": (
            "Для работы мне нужно ваше согласие на обработку персональных данных "
            "(152-ФЗ): профиль, резюме и история откликов хранятся в зашифрованном виде "
            "и используются только для поиска работы. Согласие можно отозвать в любой момент."
        ),
        "consent_accept": "Согласен",
        "consent_decline": "Отказаться",
        "consent_declined": "Без согласия бот не сможет обрабатывать данные. /start — начать заново.",
        "consent_ok": "Спасибо! Согласие сохранено.",
        "menu": "Главное меню",
        "menu_profile": "👤 Профиль",
        "menu_resume": "📄 Резюме",
        "menu_vacancies": "🔎 Вакансии",
        "menu_applications": "📊 Отклики",
        "menu_subscription": "💳 Подписка",
        "menu_settings": "⚙️ Настройки",
        "menu_help": "❓ Помощь",
        "help": (
            "Что я умею:\n"
            "/profile — заполнить профиль\n"
            "/resume — сгенерировать резюме под вакансию\n"
            "/vacancies — найти вакансии и откликнуться\n"
            "/applications — история откликов\n"
            "/subscription — тариф и лимиты\n"
            "/settings — язык и автоотправка\n"
            "/reply — подсказка ответа работодателю\n"
            "/cancel — отменить текущий шаг\n\n"
            "Ежедневный лимит откликов зависит от тарифа: Free — 5, Pro — 50, Premium — 200."
        ),
        "profile_title": "Ваш профиль",
        "profile_empty": "не заполнено",
        "profile_salary": "Ожидания: от {salary} ₽",
        "profile_choose_field": "Что хотите изменить?",
        "profile_field_saved": "Сохранено: {field}.",
        "profile_enter_value": "Введите значение для «{field}» или /cancel.",
        "profile_phone_hint": "Телефон в формате +7…, e-mail вида name@example.com, зарплата — числом.",
        "field_full_name": "ФИО",
        "field_email": "E-mail",
        "field_phone": "Телефон",
        "field_city": "Город",
        "field_desired_position": "Желаемая должность",
        "field_desired_salary": "Ожидаемая зарплата",
        "field_experience": "Опыт работы",
        "field_education": "Образование",
        "field_skills": "Навыки (через запятую)",
        "field_languages": "Языки",
        "field_portfolio": "Портфолио / ссылка",
        "invalid_email": "Похоже, это не e-mail. Пример: name@example.com",
        "invalid_salary": "Зарплата должна быть числом, например 150000.",
        "profile_value_too_long": "Слишком длинное значение — сократите до 160 символов.",
        "profile_incomplete": (
            "Профиль неполный: заполните ФИО, желаемую должность и e-mail или телефон."
        ),
        "resume_menu": "Резюме: {count}. Что сделать?",
        "resume_generate_new": "✨ Сгенерировать новое",
        "resume_list": "📚 Мои резюме",
        "resume_generate_under": "✨ Резюме под вакансию",
        "resume_generating": "Генерирую резюме…",
        "resume_ready": "Резюме «{title}» готово. Соответствие вакансии: {match}%.",
        "resume_none": "Резюме пока нет. Сначала заполните профиль и нажмите «Сгенерировать».",
        "resume_no_vacancy": "Под какую вакансию готовить резюме? Пришлите текст или ссылку, или /skip.",
        "resume_choose_vacancy": "Выберите вакансию для резюме:",
        "resume_saved": "Резюме сохранено (версия {version}).",
        "resume_cover": "Сопроводительное письмо:",
        "vacancy_prompt": "Что ищем? Пришлите ключевые слова или /skip — возьму должность из профиля.",
        "vacancy_found": "Нашёл {count} вакансий:",
        "vacancy_none": "Ничего не нашлось. Попробуйте другие ключевые слова.",
        "vacancy_card": "{title}\n🏢 {company}\n💰 {salary}\n📍 {region} · {schedule}\n{platform}\n{url}",
        "vacancy_salary_na": "зарплата не указана",
        "vacancy_apply": "✅ Откликнуться",
        "vacancy_skip": "⏭ Дальше",
        "vacancy_more": "➕ Ещё {count}",
        "apply_sent": "Отклик отправлен на «{title}». Осталось сегодня: {remaining} из {limit}.",
        "apply_manual": (
            "Площадка не принимает отклик через API. Готовое сопроводительное письмо:\n\n{letter}"
        ),
        "apply_failed": "Не удалось отправить отклик: {error}",
        "apply_blocked": "Нельзя отправить: {reason}",
        "limit_reached": (
            "Дневной лимит откликов исчерпан ({used}/{limit}). "
            "Тариф Pro — 50 откликов в день, Premium — 200: /subscription."
        ),
        "applications_title": "Последние отклики:",
        "applications_none": "Откликов пока нет. /vacancies — начать поиск.",
        "application_line": "{icon} {title} — {company} ({date})",
        "status_sent": "отправлен",
        "status_manual": "готов к ручной отправке",
        "status_failed": "ошибка",
        "status_viewed": "просмотрен",
        "status_invited": "приглашение",
        "status_rejected": "отказ",
        "subscription_title": "Тариф: {plan} · {price}",
        "subscription_limits": "Отклики: {used} из {limit} сегодня. Осталось: {remaining}.",
        "subscription_features": "Возможности: {features}",
        "subscription_expires": "Действует до {date}",
        "subscription_choose": "Выберите тариф:",
        "subscription_paid_unavailable": (
            "Онлайн-оплата пока не подключена администратором. Напишите в поддержку: "
            "доступ выдадим вручную."
        ),
        "subscription_activated": "Тариф {plan} активирован. Спасибо за оплату!",
        "settings_title": "Настройки",
        "settings_language": "Язык: {lang}",
        "settings_autoapply": "Автоотправка: {state}",
        "settings_interval": "Интервал: {minutes} мин",
        "settings_on": "включена",
        "settings_off": "выключена",
        "settings_lang_changed": "Язык изменён на русский.",
        "settings_autoapply_on": "Автоотправка включена. Проверяю новые вакансии раз в {minutes} мин.",
        "settings_autoapply_off": "Автоотправка выключена.",
        "settings_autoapply_need_profile": "Сначала заполните профиль.",
        "reply_prompt": "Пришлите сообщение работодателя: /reply текст",
        "reply_variants": "Варианты ответа:",
        "cancelled": "Отменено. /menu — главное меню.",
        "unknown": "Не понял команду. /help — список возможностей.",
        "back": "⬅️ Назад",
        "skip": "Пропустить",
        "error": "Что-то пошло не так. Попробуйте ещё раз чуть позже.",
        "blocked": "Ваш доступ заблокирован администратором.",
        "stats": "Пользователей: {users}, откликов: {applications}, сегодня: {today}.",
        "menu_platforms": "🔗 Площадки",
        "platforms_menu": "Подключённые площадки. Авторизация проходит на сайте самой площадки — бот никогда не запрашивает пароли.",
        "platforms_connect_hh": "🔗 Подключить hh.ru",
        "platforms_reconnect_hh": "🔄 Переподключить hh.ru",
        "platforms_hh_resumes": "📄 Мои резюме hh",
        "platforms_disconnect_hh": "🚫 Отключить hh.ru",
        "platforms_back": "⬅️ К площадкам",
        "platforms_hh_unconfigured": "hh.ru не настроен администратором. Попробуйте позже.",
        "platforms_hh_status": "hh.ru: {status}\nРезюме: {resume}",
        "platforms_status_connected": "подключён",
        "platforms_status_not_connected": "не подключён",
        "platforms_resume_none": "не выбрано",
        "platforms_disconnected": "hh.ru отключён.",
        "platforms_hh_resumes_list": "Выберите резюме hh.ru для откликов:",
        "platforms_hh_resume_selected": "Резюме выбрано: {title}.",
        "platforms_hh_resumes_error": "Не удалось получить резюме hh: {error}",
        "platforms_hh_expired": "Токен hh истёк — подключите аккаунт заново.",
    },
    "en": {
        "welcome": (
            "Hi {name}! I'm AutoResume — I help you job-hunt: build a profile, generate a "
            "resume tailored to a vacancy and send applications to hh.ru, SuperJob and "
            "Trudvsem."
        ),
        "consent_text": (
            "Before we start I need your consent to process personal data: profile, resume "
            "and application history are stored encrypted and used only for job search. "
            "You can withdraw consent at any time."
        ),
        "consent_accept": "I agree",
        "consent_decline": "Decline",
        "consent_declined": "Without consent I cannot process your data. /start to begin again.",
        "consent_ok": "Thank you! Consent saved.",
        "menu": "Main menu",
        "menu_profile": "👤 Profile",
        "menu_resume": "📄 Resume",
        "menu_vacancies": "🔎 Vacancies",
        "menu_applications": "📊 Applications",
        "menu_subscription": "💳 Subscription",
        "menu_settings": "⚙️ Settings",
        "menu_help": "❓ Help",
        "help": (
            "What I can do:\n"
            "/profile — fill in your profile\n"
            "/resume — generate a tailored resume\n"
            "/vacancies — search vacancies and apply\n"
            "/applications — application history\n"
            "/subscription — plan and limits\n"
            "/settings — language and auto-apply\n"
            "/reply — draft a reply to an employer\n"
            "/cancel — cancel current step\n\n"
            "Daily application limits: Free — 5, Pro — 50, Premium — 200."
        ),
        "profile_title": "Your profile",
        "profile_empty": "not set",
        "profile_salary": "Expected: from {salary} RUB",
        "profile_choose_field": "What would you like to change?",
        "profile_field_saved": "Saved: {field}.",
        "profile_enter_value": "Enter a value for “{field}” or /cancel.",
        "profile_phone_hint": "Phone like +7…, e-mail name@example.com, salary as a number.",
        "field_full_name": "Full name",
        "field_email": "E-mail",
        "field_phone": "Phone",
        "field_city": "City",
        "field_desired_position": "Desired position",
        "field_desired_salary": "Expected salary",
        "field_experience": "Work experience",
        "field_education": "Education",
        "field_skills": "Skills (comma separated)",
        "field_languages": "Languages",
        "field_portfolio": "Portfolio / link",
        "invalid_email": "That does not look like an e-mail. Example: name@example.com",
        "invalid_salary": "Salary must be a number, e.g. 150000.",
        "profile_value_too_long": "Value is too long — keep it under 160 characters.",
        "profile_incomplete": "Profile is incomplete: fill in full name, position and e-mail or phone.",
        "resume_menu": "Resumes: {count}. What next?",
        "resume_generate_new": "✨ Generate new",
        "resume_list": "📚 My resumes",
        "resume_generate_under": "✨ Resume for a vacancy",
        "resume_generating": "Generating resume…",
        "resume_ready": "Resume “{title}” is ready. Vacancy match: {match}%.",
        "resume_none": "No resumes yet. Fill in your profile and press “Generate”.",
        "resume_no_vacancy": "Which vacancy is it for? Send text or a link, or /skip.",
        "resume_choose_vacancy": "Pick a vacancy for the resume:",
        "resume_saved": "Resume saved (version {version}).",
        "resume_cover": "Cover letter:",
        "vacancy_prompt": "What are we looking for? Send keywords or /skip to use your position.",
        "vacancy_found": "Found {count} vacancies:",
        "vacancy_none": "Nothing found. Try different keywords.",
        "vacancy_card": "{title}\n🏢 {company}\n💰 {salary}\n📍 {region} · {schedule}\n{platform}\n{url}",
        "vacancy_salary_na": "salary not specified",
        "vacancy_apply": "✅ Apply",
        "vacancy_skip": "⏭ Next",
        "vacancy_more": "➕ {count} more",
        "apply_sent": "Applied to “{title}”. Left today: {remaining} of {limit}.",
        "apply_manual": "This platform does not accept API applications. Ready cover letter:\n\n{letter}",
        "apply_failed": "Could not send the application: {error}",
        "apply_blocked": "Cannot apply: {reason}",
        "limit_reached": (
            "Daily application limit reached ({used}/{limit}). "
            "Pro gives 50 a day, Premium 200: /subscription."
        ),
        "applications_title": "Recent applications:",
        "applications_none": "No applications yet. /vacancies to start.",
        "application_line": "{icon} {title} — {company} ({date})",
        "status_sent": "sent",
        "status_manual": "ready to send manually",
        "status_failed": "failed",
        "status_viewed": "viewed",
        "status_invited": "invitation",
        "status_rejected": "rejection",
        "subscription_title": "Plan: {plan} · {price}",
        "subscription_limits": "Applications: {used} of {limit} today. Left: {remaining}.",
        "subscription_features": "Features: {features}",
        "subscription_expires": "Valid until {date}",
        "subscription_choose": "Choose a plan:",
        "subscription_paid_unavailable": (
            "Online payments are not configured yet. Contact support and we will enable "
            "access manually."
        ),
        "subscription_activated": "Plan {plan} activated. Thank you!",
        "settings_title": "Settings",
        "settings_language": "Language: {lang}",
        "settings_autoapply": "Auto-apply: {state}",
        "settings_interval": "Interval: {minutes} min",
        "settings_on": "on",
        "settings_off": "off",
        "settings_lang_changed": "Language switched to English.",
        "settings_autoapply_on": "Auto-apply is on. Checking new vacancies every {minutes} min.",
        "settings_autoapply_off": "Auto-apply is off.",
        "settings_autoapply_need_profile": "Fill in your profile first.",
        "reply_prompt": "Send the employer message: /reply text",
        "reply_variants": "Reply options:",
        "cancelled": "Cancelled. /menu — main menu.",
        "unknown": "I did not get that. /help for the list of features.",
        "back": "⬅️ Back",
        "skip": "Skip",
        "error": "Something went wrong. Please try again a bit later.",
        "blocked": "Your access is blocked by the administrator.",
        "stats": "Users: {users}, applications: {applications}, today: {today}.",
        "menu_platforms": "🔗 Platforms",
        "platforms_menu": "Connected platforms. Authorization happens on the platform site itself — the bot never asks for passwords.",
        "platforms_connect_hh": "🔗 Connect hh.ru",
        "platforms_reconnect_hh": "🔄 Reconnect hh.ru",
        "platforms_hh_resumes": "📄 My hh.ru resumes",
        "platforms_disconnect_hh": "🚫 Disconnect hh.ru",
        "platforms_back": "⬅️ To platforms",
        "platforms_hh_unconfigured": "hh.ru is not configured by the administrator. Try again later.",
        "platforms_hh_status": "hh.ru: {status}\nResume: {resume}",
        "platforms_status_connected": "connected",
        "platforms_status_not_connected": "not connected",
        "platforms_resume_none": "not selected",
        "platforms_disconnected": "hh.ru disconnected.",
        "platforms_hh_resumes_list": "Pick the hh.ru resume to use for applications:",
        "platforms_hh_resume_selected": "Resume selected: {title}.",
        "platforms_hh_resumes_error": "Could not fetch hh.ru resumes: {error}",
        "platforms_hh_expired": "hh.ru token expired — reconnect the account.",
    },
}

FIELD_LABELS = {
    "ru": {
        "full_name": "ФИО",
        "email": "E-mail",
        "phone": "Телефон",
        "city": "Город",
        "desired_position": "Желаемая должность",
        "desired_salary": "Ожидаемая зарплата",
        "experience": "Опыт работы",
        "education": "Образование",
        "skills": "Навыки",
        "languages": "Языки",
        "portfolio": "Портфолио",
    },
    "en": {
        "full_name": "Full name",
        "email": "E-mail",
        "phone": "Phone",
        "city": "City",
        "desired_position": "Desired position",
        "desired_salary": "Expected salary",
        "experience": "Work experience",
        "education": "Education",
        "skills": "Skills",
        "languages": "Languages",
        "portfolio": "Portfolio",
    },
}


def normalize_locale(locale: str | None) -> str:
    if locale and locale.lower().startswith("en"):
        return "en"
    return DEFAULT_LOCALE


def t(key: str, locale: str | None = None, **kwargs) -> str:
    locale = normalize_locale(locale)
    template = STRINGS.get(locale, STRINGS[DEFAULT_LOCALE]).get(key) or STRINGS[DEFAULT_LOCALE].get(key, key)
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError):
            return template
    return template


def field_label(field: str, locale: str | None = None) -> str:
    locale = normalize_locale(locale)
    return FIELD_LABELS.get(locale, FIELD_LABELS[DEFAULT_LOCALE]).get(field, field)
