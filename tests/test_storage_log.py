from conftest import make_result
from storage import list_leads, list_processing_log, log_processing, save_lead


def test_log_processing_roundtrip(tmp_db):
    journal_id = log_processing(
        {
            "request_key": "abc123",
            "input_text": "анонимизированный текст [ИМЯ_1]",
            "output_json": {"category": "пакет_документов", "escalate": False},
            "status": "ok",
            "duration_ms": 4200,
        }
    )
    assert journal_id > 0

    entries = list_processing_log()
    assert len(entries) == 1
    entry = entries[0]
    assert entry["status"] == "ok"
    assert entry["request_key"] == "abc123"
    assert entry["output"]["category"] == "пакет_документов"
    assert entry["duration_ms"] == 4200


def test_log_processing_error_entry(tmp_db):
    log_processing(
        {
            "request_key": "err1",
            "input_text": "текст",
            "error": "schema validation failed",
            "status": "error",
            "duration_ms": 100,
        }
    )
    entry = list_processing_log()[0]
    assert entry["status"] == "error"
    assert entry["error"] == "schema validation failed"
    assert entry["output"] is None


def test_save_lead_keeps_confidence(tmp_db):
    result = make_result(confidence="medium")
    lead_id = save_lead(
        {
            "company": result.company,
            "client_type": result.key_data.client_type,
            "has_website": result.key_data.has_website,
            "employees": result.key_data.employees,
            "data_channels": result.key_data.data_channels,
            "lead_type": result.lead_type,
            "niche": result.niche,
            "product": result.product,
            "urgency": result.urgency,
            "confidence": result.confidence,
            "needs_human": True,
            "human_reason": result.human_reason,
            "summary": result.summary,
            "next_step": result.next_step,
            "missing_data": result.missing_data,
            "reply_draft": result.reply_draft,
            "anonymized_text": "[ИМЯ_1] нужны документы",
            "anonymization_log": "1 имя, 1 телефон",
        },
        request_key="key-001",
    )
    assert lead_id > 0
    saved = list_leads()[0]
    assert saved["confidence"] == "medium"
    assert saved["needs_human"] is True
    assert saved["anonymized_text"] == "[ИМЯ_1] нужны документы"
