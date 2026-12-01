import json
import logging
import time
import uuid
from dataclasses import dataclass

from gigachat_client import GigaChatError, SchemaError, get_client, is_configured
from lead import LeadContact
from models import LeadResult, build_response_format, build_result
from policy import apply_policy, apply_safe_draft, check_draft
from privacy import anonymize, format_counts, restore_lead
from prompts import (
    SYSTEM_PROMPT,
    build_policy_retry_message,
    build_schema_retry_message,
    build_text_json_instruction,
    build_user_message,
)

MAX_INPUT_CHARS = 4000

logger = logging.getLogger(__name__)


class AnalyzerError(Exception):
    def __init__(self, user_message: str, details: str = "") -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.details = details


@dataclass
class AnalysisOutcome:
    result: LeadResult
    warnings: list[str]
    model: str
    duration: float
    anonymized_text: str = ""
    anonymization_log: str = ""


def _parse_json(raw: str) -> dict:
    text = (raw or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("JSON object not found")
    payload = json.loads(text[start : end + 1])
    if not isinstance(payload, dict):
        raise TypeError("JSON root is not an object")
    return payload


def _extract_result(client, messages: list[dict[str, str]]) -> tuple[LeadResult, object]:
    working_messages = list(messages)
    response_format = build_response_format()
    try:
        response = client.chat(working_messages, response_format=response_format)
    except SchemaError:
        logger.warning("GigaChat does not accept JSON schema, switching to text JSON mode")
        response_format = None
        working_messages = working_messages + [
            {"role": "user", "content": build_text_json_instruction()}
        ]
        response = client.chat(working_messages, response_format=None)

    try:
        return build_result(_parse_json(response.content)), response
    except Exception:
        logger.warning("GigaChat returned invalid JSON, retrying")
        retry_messages = working_messages + [
            {"role": "assistant", "content": response.content[:6000]},
            {"role": "user", "content": build_schema_retry_message(response.content)},
        ]
        retry = client.chat(retry_messages, response_format=response_format)
        try:
            return build_result(_parse_json(retry.content)), retry
        except Exception as retry_exc:
            raise AnalyzerError(
                "GigaChat вернул ответ в неверном формате. Попробуйте обработать запрос ещё раз. "
                "Если ошибка повторяется, передайте запрос человеку.",
                f"schema validation failed: {type(retry_exc).__name__}",
            ) from retry_exc


def analyze_request(text: str, contact: LeadContact | None = None) -> AnalysisOutcome:
    source = (text or "").strip()
    if not source:
        raise AnalyzerError("Введите текст запроса — поле не должно быть пустым.")
    if len(source) > MAX_INPUT_CHARS:
        raise AnalyzerError(
            f"Текст слишком длинный: {len(source)} символов. Максимум — {MAX_INPUT_CHARS}."
        )
    if not is_configured():
        raise AnalyzerError(
            "Не настроен доступ к GigaChat. Откройте .env и заполните GIGACHAT_CREDENTIALS. "
            "Инструкция — в README.md."
        )

    privacy = anonymize(source, contact)

    client = get_client()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_message(privacy.text)},
    ]

    request_id = uuid.uuid4().hex[:8]
    started = time.monotonic()
    logger.info("analyze start request_id=%s chars=%d", request_id, len(source))

    try:
        result, response = _extract_result(client, messages)
    except GigaChatError as exc:
        logger.warning("analyze gigachat error request_id=%s details=%s", request_id, exc.details)
        raise

    warnings: list[str] = []
    result, policy_warnings = apply_policy(result, source)
    warnings.extend(policy_warnings)

    violations = check_draft(result.reply_draft)
    if violations:
        logger.info(
            "draft policy violations request_id=%s count=%d",
            request_id,
            len(violations),
        )
        retry_messages = messages + [
            {"role": "assistant", "content": response.content[:6000]},
            {"role": "user", "content": build_policy_retry_message(violations)},
        ]
        try:
            corrected, corrected_response = _extract_result(client, retry_messages)
            corrected, corrected_warnings = apply_policy(corrected, source)
            corrected_violations = check_draft(corrected.reply_draft)
            if corrected_violations:
                result = apply_safe_draft(corrected, corrected_violations)
                warnings.extend(corrected_warnings)
                warnings.append(
                    "Черновик заменён нейтральным текстом: модель повторно нарушила правила."
                )
            else:
                result = corrected
                response = corrected_response
                warnings.extend(corrected_warnings)
                warnings.append("Черновик исправлен после проверки правил.")
        except (GigaChatError, AnalyzerError) as exc:
            details = getattr(exc, "details", type(exc).__name__)
            logger.warning("policy retry failed request_id=%s details=%s", request_id, details)
            result = apply_safe_draft(result, violations)
            warnings.append(
                "Черновик заменён нейтральным текстом: не удалось проверить исправление."
            )

    result, leftovers = restore_lead(result, privacy.mapping)
    if leftovers:
        warnings.append(
            "В ответе остались нераспознанные токены анонимизации: " + ", ".join(leftovers)
        )

    duration = time.monotonic() - started
    logger.info(
        "analyze done request_id=%s duration=%.2fs lead_type=%s product=%s human=%s warnings=%d",
        request_id,
        duration,
        result.lead_type,
        result.product,
        result.needs_human,
        len(warnings),
    )
    return AnalysisOutcome(
        result=result,
        warnings=warnings,
        model=getattr(response, "model", ""),
        duration=duration,
        anonymized_text=privacy.text,
        anonymization_log=format_counts(privacy.counts),
    )
