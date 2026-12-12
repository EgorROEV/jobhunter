"""Локализация: полнота словарей и ключевые строки."""
from __future__ import annotations

from app.bot.i18n import FIELD_LABELS, STRINGS, field_label, normalize_locale, t


def test_both_locales_have_identical_keys():
    ru_keys = set(STRINGS["ru"])
    en_keys = set(STRINGS["en"])
    assert ru_keys == en_keys, f"рассинхронизация: {ru_keys ^ en_keys}"


def test_no_empty_translations():
    for locale, strings in STRINGS.items():
        for key, value in strings.items():
            assert value.strip(), f"{locale}.{key} пустой"


def test_field_labels_cover_profile_fields():
    from app.services.users import PROFILE_FIELDS

    for locale in ("ru", "en"):
        assert set(FIELD_LABELS[locale]) == set(PROFILE_FIELDS)


def test_translation_with_parameters():
    assert "Иван" in t("welcome", "ru", name="Иван")
    assert "Ivan" in t("welcome", "en", name="Ivan")
    assert t("limit_reached", "ru", used=5, limit=5).startswith("Дневной лимит")


def test_unknown_key_returns_key():
    assert t("no_such_key", "ru") == "no_such_key"


def test_locale_normalization():
    assert normalize_locale("en-US") == "en"
    assert normalize_locale("ru") == "ru"
    assert normalize_locale(None) == "ru"
    assert normalize_locale("de") == "ru"


def test_field_label_fallback():
    assert field_label("skills", "ru") == "Навыки"
    assert field_label("unknown_field", "ru") == "unknown_field"
