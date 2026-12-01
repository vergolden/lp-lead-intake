from conftest import make_result
from escalation import decide


def test_low_confidence_escalates():
    decision = decide(make_result(confidence="low"))
    assert decision.escalate is True
    assert any("confidence=low" in reason for reason in decision.reasons)


def test_needs_human_escalates_with_reason():
    result = make_result(needs_human=True, human_reason="требование регулятора")
    decision = decide(result)
    assert decision.escalate is True
    assert any("требование регулятора" in reason for reason in decision.reasons)


def test_confident_clean_lead_does_not_escalate():
    decision = decide(make_result())
    assert decision.escalate is False
    assert decision.reasons == []


def test_error_escalates_even_without_result():
    decision = decide(None, error="schema validation failed")
    assert decision.escalate is True
    assert any("schema validation failed" in reason for reason in decision.reasons)


def test_medium_confidence_alone_does_not_escalate():
    decision = decide(make_result(confidence="medium"))
    assert decision.escalate is False


def test_missing_data_escalates_even_with_high_confidence():
    decision = decide(make_result(confidence="high", missing_data=["тип клиента"]))
    assert decision.escalate is True
    assert any("тип клиента" in reason for reason in decision.reasons)
