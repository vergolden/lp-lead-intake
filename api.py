"""LP Lead Intake API: вход заявок -> GigaChat -> контроль качества -> SQLite + журнал.

Запуск: uvicorn api:app --host 127.0.0.1 --port 8000
Вход: POST /ingest {"text": "...", "contact": {"name","phone","email"} (опционально)}
Результат: JSON по схеме кейс-лаборатории (category/summary/priority/next_action/
fields/confidence/escalate) + запись в leads и журнал processing_log.
Текст проходит маскирование перед передачей модели и записью в журнал;
переданные отдельно контакты сохраняются в карточке заявки.
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from analyzer import MAX_INPUT_CHARS, AnalysisOutcome, AnalyzerError, analyze_request
from escalation import decide
from envelope import build_envelope, build_safe_envelope
from gigachat_client import GigaChatError, is_configured
from lead import LeadContact
from models import LeadResult
from privacy import anonymize
from storage import list_leads, list_processing_log, log_processing, save_lead

logger = logging.getLogger("lp_lead_intake.api")

app = FastAPI(
    title="LP Lead Intake API",
    description="Автоматический первичный разбор заявок Legal Privacy с контролем качества",
)


class ContactIn(BaseModel):
    name: str = ""
    phone: str = ""
    email: str = ""


class IngestRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_INPUT_CHARS)
    contact: ContactIn | None = None
    request_key: str | None = None


def _request_key(text: str, contact: ContactIn | None) -> str:
    raw = text.strip() + "|" + (contact.phone if contact else "") + "|" + (contact.email if contact else "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _lead_record(outcome: AnalysisOutcome, contact: ContactIn | None, escalate: bool) -> dict[str, Any]:
    result = outcome.result
    return {
        "created_at": "",
        "status": "Новая",
        "owner": "Менеджер по заявкам",
        "name": contact.name if contact else "",
        "phone": contact.phone if contact else "",
        "email": contact.email if contact else "",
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
        "needs_human": escalate,
        "human_reason": result.human_reason,
        "summary": result.summary,
        "next_step": result.next_step,
        "missing_data": result.missing_data,
        "reply_draft": result.reply_draft,
        "anonymized_text": outcome.anonymized_text,
        "anonymization_log": outcome.anonymization_log,
        "notification": "Требуется проверка специалиста" if escalate else "",
    }


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "giga_configured": is_configured()}


@app.post("/ingest")
def ingest(request: IngestRequest) -> dict[str, Any]:
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Поле text обязательно и не может быть пустым")
    if len(text) > MAX_INPUT_CHARS:
        raise HTTPException(
            status_code=400,
            detail=f"Текст слишком длинный: {len(text)} символов, максимум {MAX_INPUT_CHARS}",
        )

    contact = request.contact
    request_key = request.request_key or _request_key(text, contact)
    started = time.monotonic()
    input_for_log = ""

    try:
        outcome = analyze_request(text, LeadContact(**contact.model_dump()) if contact else None)
    except (AnalyzerError, GigaChatError) as exc:
        error = getattr(exc, "details", "") or str(exc)
        duration_ms = int((time.monotonic() - started) * 1000)
        # В журнал ошибок тоже попадает вход - но только анонимизированная версия.
        try:
            input_for_log = anonymize(
                text, LeadContact(**contact.model_dump()) if contact else None
            ).text
        except Exception:
            input_for_log = ""
        journal_id = log_processing(
            {
                "request_key": request_key,
                "input_text": input_for_log,
                "error": error,
                "status": "error",
                "duration_ms": duration_ms,
            }
        )
        logger.warning("ingest error journal_id=%s details=%s", journal_id, error)
        return build_safe_envelope(error=error, journal_id=journal_id, duration_ms=duration_ms)

    result: LeadResult = outcome.result
    input_for_log = outcome.anonymized_text

    if (not contact or not any((contact.name.strip(), contact.phone.strip(), contact.email.strip()))) and "контактные данные" not in result.missing_data:
        result.missing_data.append("контактные данные")

    decision = decide(result)
    duration_ms = int((time.monotonic() - started) * 1000)

    lead_id = save_lead(_lead_record(outcome, contact, decision.escalate), request_key=request_key)
    envelope = build_envelope(
        result,
        escalate=decision.escalate,
        reasons=decision.reasons,
        lead_id=lead_id,
        status="escalated" if decision.escalate else "ok",
        model=outcome.model,
        duration_ms=duration_ms,
        warnings=outcome.warnings,
    )
    journal_id = log_processing(
        {
            "request_key": request_key,
            "input_text": input_for_log,
            "output_json": envelope,
            "status": "escalated" if decision.escalate else "ok",
            "duration_ms": duration_ms,
        }
    )
    envelope["meta"]["journal_id"] = journal_id
    logger.info(
        "ingest ok lead_id=%s journal_id=%s escalate=%s category=%s",
        lead_id,
        journal_id,
        decision.escalate,
        envelope["category"],
    )
    return envelope


@app.get("/leads")
def leads(limit: int = 20) -> list[dict[str, Any]]:
    return list_leads(max(min(limit, 100), 1))


@app.get("/journal")
def journal(limit: int = 20) -> list[dict[str, Any]]:
    """Журнал обработки (аудит): вход (анонимизированный) + результат/ошибка + статус."""
    return list_processing_log(max(min(limit, 100), 1))
