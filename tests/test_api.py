import pytest
from fastapi.testclient import TestClient

import api
from analyzer import AnalysisOutcome, AnalyzerError
from conftest import make_result


@pytest.fixture
def client(tmp_db, monkeypatch):
    return TestClient(api.app)


def _fake_analyze(result=None):
    def _inner(text, contact=None):
        return AnalysisOutcome(
            result=result or make_result(),
            warnings=[],
            model="test-model",
            duration=0.5,
            anonymized_text="[ИМЯ_1] нужны документы по персональным данным",
            anonymization_log="1 имя",
        )

    return _inner


def test_ingest_success(client, monkeypatch):
    monkeypatch.setattr(api, "analyze_request", _fake_analyze())
    response = client.post("/ingest", json={"text": "Нужны документы для салона красоты", "contact": {"name": "Иван"}})
    assert response.status_code == 200
    data = response.json()
    for key in ("category", "summary", "priority", "next_action", "fields", "confidence", "escalate"):
        assert key in data
    assert data["escalate"] is False
    assert data["category"] == "разработка_документов"
    assert data["meta"]["status"] == "ok"
    assert data["meta"]["lead_id"] > 0
    assert data["meta"]["journal_id"] > 0


def test_ingest_low_confidence_escalates(client, monkeypatch):
    monkeypatch.setattr(api, "analyze_request", _fake_analyze(make_result(confidence="low")))
    response = client.post("/ingest", json={"text": "текст"})
    assert response.status_code == 200
    data = response.json()
    assert data["escalate"] is True
    assert data["meta"]["status"] == "escalated"
    assert any("confidence=low" in reason for reason in data["escalation_reasons"])


def test_ingest_analyzer_error_returns_safe_result(client, monkeypatch):
    def _boom(text, contact=None):
        raise AnalyzerError("Не удалось обработать запрос", "schema validation failed")

    monkeypatch.setattr(api, "analyze_request", _boom)
    response = client.post("/ingest", json={"text": "текст заявки"})
    assert response.status_code == 200  # безопасный результат, не HTTP-ошибка
    data = response.json()
    assert data["escalate"] is True
    assert data["confidence"] == "low"
    assert data["meta"]["status"] == "error"
    assert "Передать менеджеру" in data["next_action"]


def test_ingest_empty_text_rejected(client):
    response = client.post("/ingest", json={"text": "   "})
    assert response.status_code == 400


def test_ingest_missing_contact_added_to_missing_data(client, monkeypatch):
    monkeypatch.setattr(api, "analyze_request", _fake_analyze())
    response = client.post("/ingest", json={"text": "Нужны документы"})
    data = response.json()
    assert "контактные данные" in data["fields"]["missing_data"]
    assert data["escalate"] is True
    assert "Передать менеджеру" in data["next_action"]


def test_journal_endpoint_after_ingest(client, monkeypatch):
    monkeypatch.setattr(api, "analyze_request", _fake_analyze())
    client.post("/ingest", json={"text": "Первая заявка", "contact": {"name": "Иван"}})
    client.post("/ingest", json={"text": "Вторая заявка", "contact": {"name": "Иван"}})
    response = client.get("/journal")
    assert response.status_code == 200
    entries = response.json()
    assert len(entries) == 2
    assert {entry["status"] for entry in entries} == {"ok"}
    # В журнале - только анонимизированный текст, оригинал с ПДн не сохраняется
    assert all("Первая заявка" not in (entry["input_text"] or "") for entry in entries)


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "giga_configured" in response.json()
