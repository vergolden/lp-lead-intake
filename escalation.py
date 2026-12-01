"""Правила эскалации: если модель не уверена или обработка сорвалась,
заявка уходит человеку, а не додумывается."""

from dataclasses import dataclass, field

from models import LeadResult


@dataclass
class EscalationDecision:
    escalate: bool
    reasons: list[str] = field(default_factory=list)


def decide(result: LeadResult | None, error: str | None = None) -> EscalationDecision:
    """Итоговое решение по эскалации.

    Правила:
    - ошибка разбора (невалидный JSON, сбой API) -> эскалация;
    - confidence == "low" -> эскалация;
    - модель сама попросила человека (needs_human) -> эскалация.
    """
    if error or result is None:
        reason = f"ошибка автоматической обработки: {error}" if error else "нет результата разбора"
        return EscalationDecision(escalate=True, reasons=[reason])

    reasons: list[str] = []
    if result.confidence == "low":
        reasons.append("низкая уверенность модели (confidence=low)")
    if result.missing_data:
        reasons.append("недостаточно данных: " + ", ".join(result.missing_data))
    if result.needs_human:
        if result.human_reason and result.human_reason != "не требуется":
            reasons.append(f"правило передачи специалисту: {result.human_reason}")
        else:
            reasons.append("правило передачи специалисту")
    return EscalationDecision(escalate=bool(reasons), reasons=reasons)
