import pytest

from conftest import make_result
from models import LeadResult, build_result, normalize_category, normalize_confidence


def test_confidence_normalization_russian_words():
    assert normalize_confidence("высокая") == "high"
    assert normalize_confidence("низкая") == "low"
    assert normalize_confidence("средняя") == "medium"


def test_confidence_normalization_default_medium():
    assert normalize_confidence("") == "medium"
    assert normalize_confidence(None) == "medium"
    assert normalize_confidence("непонятно что") == "medium"


def test_build_result_requires_confidence():
    payload = {
        "company": "Салон",
        "summary": "Суть",
        "lead_type": "целевой",
        "niche": "beauty",
        "product": "Пакет для beauty",
        "key_data": {},
        "missing_data": [],
        "urgency": "обычная",
        "next_step": "Ответить",
        "reply_draft": "Черновик",
        "needs_human": False,
        "human_reason": "не требуется",
        # confidence отсутствует
    }
    with pytest.raises(Exception):
        LeadResult.model_validate(payload)


def test_build_result_normalizes_payload_with_confidence():
    payload = {
        "company": "Салон",
        "summary": "Суть запроса",
        "lead_type": "целевой",
        "niche": "fitness",
        "product": "Пакет для fitness",
        "key_data": {"client_type": "ИП", "has_website": "да", "employees": "нет", "data_channels": "формы"},
        "missing_data": [],
        "urgency": "высокая",
        "confidence": "высокая",
        "next_step": "Ответить клиенту",
        "reply_draft": "Черновик ответа",
        "needs_human": False,
        "human_reason": "не требуется",
    }
    result = build_result(payload)
    assert result.confidence == "high"
    assert result.urgency == "высокая"
    assert result.key_data.has_website == "да"


def test_lead_result_schema_enum_values():
    result = make_result(confidence="low")
    assert result.confidence == "low"


def test_normalize_category_from_llm_values():
    assert normalize_category("аудит_сайта", "целевой", "Аудит сайта") == "аудит_сайта"
    assert normalize_category("разработка_документов", "целевой", "Пакет для beauty") == "разработка_документов"
    assert normalize_category("регистрация_ркн", "целевой", "Не ясно") == "регистрация_ркн"
    assert normalize_category("консультация", "целевой", "Не ясно") == "консультация"
    assert normalize_category("другое", "нецелевой", "Не наш профиль") == "другое"


def test_normalize_category_recovers_human_variants():
    assert normalize_category("нужна регистрация оператора в РКН", "целевой", "Не ясно") == "регистрация_ркн"
    assert normalize_category("проверка сайта на соответствие 152-ФЗ", "целевой", "Не ясно") == "аудит_сайта"


def test_normalize_category_fallback_from_lead_fields():
    # Модель не вернула категорию - восстанавливаем из квалификации и продукта
    assert normalize_category("", "нецелевой", "Не наш профиль") == "другое"
    assert normalize_category("", "целевой", "Пакет для edtech") == "разработка_документов"
    assert normalize_category("", "целевой", "Аудит сайта") == "аудит_сайта"
    assert normalize_category("", "неясно", "Не ясно") == "другое"
    assert normalize_category("", "целевой", "Не ясно") == "консультация"


def test_build_result_includes_category():
    result = build_result(
        {
            "company": "Салон",
            "summary": "Нужен пакет документов",
            "category": "разработка_документов",
            "lead_type": "целевой",
            "niche": "beauty",
            "product": "Пакет для beauty",
            "key_data": {},
            "missing_data": [],
            "urgency": "обычная",
            "confidence": "high",
            "next_step": "Ответить",
            "reply_draft": "Черновик",
            "needs_human": False,
            "human_reason": "не требуется",
        }
    )
    assert result.category == "разработка_документов"
