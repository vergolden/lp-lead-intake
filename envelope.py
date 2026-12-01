"""Проекция результата разбора на схему кейс-лаборатории.

Внешний контракт сервиса - плоский JSON по схеме ДЗ:
category, summary, priority, next_action, fields, confidence, escalate.
Богатый разбор LP (ниша, продукт, черновик, анонимизация) едет в lp_details:
он нужен менеджеру, но наружный контракт остаётся простым.

Категории и правила приоритета согласованы с ведущим юристом LP (Татьяна, 22.11.2026):
- категория - одно из пяти значений её классификации (приходит из LLM, normalize_category
  восстанавливает при сбое);
- высокий приоритет: проверки/письма/предписания РКН (категория "консультация"),
  консультации и аудиты сайтов;
- правила черновика ответа пока базовые, будут донастроены по фактическому опыту.
"""

from typing import Any

from models import LeadResult

CATEGORY_AUDIT = "аудит_сайта"
CATEGORY_DOCS = "разработка_документов"
CATEGORY_RKN_REG = "регистрация_ркн"
CATEGORY_CONSULT = "консультация"
CATEGORY_OTHER = "другое"

CATEGORY_LABELS = {
    CATEGORY_AUDIT: "Аудит сайта",
    CATEGORY_DOCS: "Разработка документов",
    CATEGORY_RKN_REG: "Регистрация в РКН",
    CATEGORY_CONSULT: "Консультация",
    CATEGORY_OTHER: "Другое",
}

# Категории, которые Татьяна прогоняет вне очереди (22.11.2026):
# РКН-ситуации попадают в "консультацию", аудиты - коммерчески горячие.
HIGH_PRIORITY_CATEGORIES = {CATEGORY_CONSULT, CATEGORY_AUDIT}


def to_category(result: LeadResult) -> str:
    return result.category


def to_priority(result: LeadResult, escalate: bool) -> str:
    if result.urgency == "высокая":
        return "high"
    if to_category(result) in HIGH_PRIORITY_CATEGORIES:
        return "high"
    if escalate:
        return "medium"
    if to_category(result) == CATEGORY_OTHER and result.lead_type == "нецелевой":
        return "low"
    return "medium"


def to_fields(result: LeadResult) -> dict[str, Any]:
    return {
        "company": result.company,
        "client_type": result.key_data.client_type,
        "has_website": result.key_data.has_website,
        "employees": result.key_data.employees,
        "data_channels": result.key_data.data_channels,
        "niche": result.niche,
        "product": result.product,
        "missing_data": result.missing_data,
    }


def build_envelope(
    result: LeadResult,
    *,
    escalate: bool,
    reasons: list[str],
    lead_id: int | None = None,
    journal_id: int | None = None,
    status: str = "ok",
    model: str = "",
    duration_ms: int = 0,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "category": to_category(result),
        "summary": result.summary,
        "priority": to_priority(result, escalate),
        "next_action": "Передать менеджеру: требуется ручная проверка заявки" if escalate else result.next_step,
        "fields": to_fields(result),
        "confidence": result.confidence,
        "escalate": escalate,
        "escalation_reasons": reasons,
        "meta": {
            "status": status,
            "lead_id": lead_id,
            "journal_id": journal_id,
            "model": model,
            "duration_ms": duration_ms,
            "warnings": warnings or [],
        },
        "lp_details": result.model_dump(),
    }


def build_safe_envelope(
    *,
    error: str,
    journal_id: int | None = None,
    duration_ms: int = 0,
) -> dict[str, Any]:
    """Безопасный результат при сбое разбора: эскалация вместо выдуманных данных."""
    return {
        "category": CATEGORY_OTHER,
        "summary": "Нужны уточнения: заявка не прошла автоматический разбор",
        "priority": "high",
        "next_action": "Передать менеджеру: требуется ручная обработка заявки",
        "fields": {},
        "confidence": "low",
        "escalate": True,
        "escalation_reasons": [f"ошибка автоматической обработки: {error}"],
        "meta": {
            "status": "error",
            "lead_id": None,
            "journal_id": journal_id,
            "model": "",
            "duration_ms": duration_ms,
            "warnings": [],
        },
        "lp_details": None,
    }
