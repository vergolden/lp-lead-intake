from conftest import make_result
from envelope import build_envelope, build_safe_envelope, to_category, to_priority


def test_category_comes_from_result():
    assert to_category(make_result(category="разработка_документов")) == "разработка_документов"
    assert to_category(make_result(category="регистрация_ркн")) == "регистрация_ркн"


def test_priority_high_on_urgency():
    assert to_priority(make_result(urgency="высокая"), escalate=False) == "high"


def test_priority_high_for_consult_and_audit_tatiana_rule():
    # Правило Татьяны 22.11: консультации (в т.ч. РКН) и аудиты сайтов - вне очереди
    assert to_priority(make_result(category="консультация"), escalate=False) == "high"
    assert to_priority(make_result(category="аудит_сайта"), escalate=False) == "high"


def test_priority_medium_for_docs_and_rkn_registration():
    assert to_priority(make_result(category="разработка_документов"), escalate=False) == "medium"
    assert to_priority(make_result(category="регистрация_ркн"), escalate=False) == "medium"


def test_priority_low_for_off_profile():
    assert to_priority(
        make_result(category="другое", lead_type="нецелевой"), escalate=False
    ) == "low"


def test_priority_medium_for_escalated_docs():
    assert to_priority(
        make_result(category="разработка_документов", needs_human=True), escalate=True
    ) == "medium"


def test_envelope_has_required_keys():
    envelope = build_envelope(make_result(), escalate=False, reasons=[])
    required = {"category", "summary", "priority", "next_action", "fields", "confidence", "escalate"}
    assert required.issubset(envelope.keys())
    assert envelope["escalate"] is False
    assert envelope["confidence"] == "high"
    assert envelope["category"] == "разработка_документов"
    assert envelope["priority"] == "medium"
    assert envelope["fields"]["company"] == "Компания"


def test_safe_envelope_is_escalated():
    safe = build_safe_envelope(error="boom")
    assert safe["escalate"] is True
    assert safe["confidence"] == "low"
    assert safe["priority"] == "high"
    assert safe["category"] == "другое"
    assert safe["meta"]["status"] == "error"
    assert "boom" in safe["escalation_reasons"][0]
