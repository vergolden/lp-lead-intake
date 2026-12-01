"""Локальное хранилище заявок в SQLite.

Тонкая обёртка без Streamlit и GigaChat: сохраняет разобранную заявку,
ведёт уведомления для менеджера и готовит CSV для выгрузки.
Оригинальный текст заявки не сохраняется — только анонимизированная версия.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import sqlite3
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from models import LEAD_TYPE_LABELS, NICHE_LABELS, PRODUCT_LABELS, URGENCY_LABELS

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = "leads.db"
DEFAULT_STATUS = "Новая"
DEFAULT_OWNER = "Менеджер по заявкам"

NO_ANONYMIZATION = "нет замен"
UNKNOWN_ANONYMIZATION = "—"

CSV_DELIMITER = ";"
CSV_BOM = "\ufeff"
DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t")

CSV_HEADERS = (
    "ID",
    "Дата",
    "Статус",
    "Ответственный",
    "Имя",
    "Телефон",
    "Почта",
    "Компания",
    "Тип клиента",
    "Сайт",
    "Сотрудники",
    "Каналы сбора данных",
    "Тип лида",
    "Ниша",
    "Продукт",
    "Срочность",
    "Нужен человек",
    "Причина",
    "Суть",
    "Следующий шаг",
    "Чего не хватает",
    "Черновик ответа",
    "Анонимизированный текст",
    "Замены анонимизации",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Новая',
    owner TEXT NOT NULL DEFAULT 'Менеджер по заявкам',
    name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    company TEXT NOT NULL DEFAULT '',
    client_type TEXT NOT NULL DEFAULT '',
    has_website TEXT NOT NULL DEFAULT '',
    employees TEXT NOT NULL DEFAULT '',
    data_channels TEXT NOT NULL DEFAULT '[]',
    lead_type TEXT NOT NULL DEFAULT '',
    niche TEXT NOT NULL DEFAULT '',
    product TEXT NOT NULL DEFAULT '',
    urgency TEXT NOT NULL DEFAULT '',
    confidence TEXT NOT NULL DEFAULT '',
    needs_human INTEGER NOT NULL DEFAULT 0,
    human_reason TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    next_step TEXT NOT NULL DEFAULT '',
    missing_data TEXT NOT NULL DEFAULT '[]',
    reply_draft TEXT NOT NULL DEFAULT '',
    anonymized_text TEXT NOT NULL DEFAULT '',
    anonymization_log TEXT,
    request_key TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    message TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS processing_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    request_key TEXT,
    input_text TEXT NOT NULL DEFAULT '',
    output_json TEXT,
    error TEXT,
    status TEXT NOT NULL DEFAULT 'ok',
    duration_ms INTEGER
);

CREATE INDEX IF NOT EXISTS idx_leads_created_at ON leads(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_unread ON notifications(is_read);
CREATE INDEX IF NOT EXISTS idx_processing_log_created_at ON processing_log(created_at DESC);
"""

INSERT_LEAD_SQL = """
INSERT INTO leads (
    created_at,
    status,
    owner,
    name,
    phone,
    email,
    company,
    client_type,
    has_website,
    employees,
    data_channels,
    lead_type,
    niche,
    product,
    urgency,
    confidence,
    needs_human,
    human_reason,
    summary,
    next_step,
    missing_data,
    reply_draft,
    anonymized_text,
    anonymization_log,
    request_key
) VALUES (
    :created_at,
    :status,
    :owner,
    :name,
    :phone,
    :email,
    :company,
    :client_type,
    :has_website,
    :employees,
    :data_channels,
    :lead_type,
    :niche,
    :product,
    :urgency,
    :confidence,
    :needs_human,
    :human_reason,
    :summary,
    :next_step,
    :missing_data,
    :reply_draft,
    :anonymized_text,
    :anonymization_log,
    :request_key
)
"""

INSERT_NOTIFICATION_SQL = """
INSERT INTO notifications (lead_id, created_at, message)
VALUES (?, ?, ?)
"""

SELECT_LEADS_SQL = "SELECT * FROM leads ORDER BY id DESC LIMIT ?"
SELECT_ALL_LEADS_SQL = "SELECT * FROM leads ORDER BY id DESC"
SELECT_LOG_SQL = "SELECT * FROM processing_log ORDER BY id DESC LIMIT ?"
SELECT_UNREAD_NOTIFICATIONS_SQL = """
SELECT id, lead_id, created_at, message, is_read
FROM notifications
WHERE is_read = 0
ORDER BY id DESC
LIMIT ?
"""
SELECT_NOTIFICATIONS_SQL = """
SELECT id, lead_id, created_at, message, is_read
FROM notifications
ORDER BY id DESC
LIMIT ?
"""


class StorageError(RuntimeError):
    """Понятная для пользователя ошибка локальной базы."""


def _resolve_path(path: str | Path | None = None) -> Path:
    raw = str(path) if path is not None else os.getenv("LEADS_DB_PATH", "")
    raw = raw.strip()
    candidate = Path(raw).expanduser() if raw else Path(DEFAULT_DB_PATH)
    if not candidate.is_absolute():
        candidate = BASE_DIR / candidate
    return candidate


def _restrict_permissions(db_path: Path) -> None:
    with suppress(OSError):
        db_path.chmod(0o600)


def _migrate(connection: sqlite3.Connection) -> None:
    """Добавляет колонки, которых нет в старой базе. Строки не перезаписываются."""
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(leads)")}
    if "anonymization_log" not in columns:
        connection.execute("ALTER TABLE leads ADD COLUMN anonymization_log TEXT")
    if "confidence" not in columns:
        connection.execute(
            "ALTER TABLE leads ADD COLUMN confidence TEXT NOT NULL DEFAULT ''"
        )


def display_anonymization_log(value: Any) -> str:
    """NULL: журнала не было (старая запись); пусто: ПДн в тексте не найдены."""
    if value is None:
        return UNKNOWN_ANONYMIZATION
    return str(value).strip() or NO_ANONYMIZATION


@contextmanager
def _connect(path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    db_path = _resolve_path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not db_path.exists()
    try:
        connection = sqlite3.connect(db_path, timeout=5)
    except sqlite3.Error as exc:
        raise StorageError("Не удалось открыть локальную базу заявок.") from exc

    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        _migrate(connection)
        connection.commit()
        if is_new:
            _restrict_permissions(db_path)
        yield connection
    except sqlite3.Error as exc:
        connection.rollback()
        raise StorageError("Ошибка при работе с локальной базой заявок.") from exc
    else:
        connection.commit()
    finally:
        connection.close()


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "да" if value else "нет"
    return str(value).strip()


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, Iterable):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


def _load_list(raw: Any) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return [str(raw)]
    if isinstance(parsed, list):
        return [str(item) for item in parsed]
    return [str(parsed)]


def format_datetime(value: Any) -> str:
    text = _as_text(value)
    if not text:
        return ""
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return text
    return moment.strftime("%d.%m.%Y %H:%M")


def _lead_values(record: Mapping[str, Any], request_key: str | None) -> dict[str, Any]:
    return {
        "created_at": _as_text(record.get("created_at")) or _now(),
        "status": _as_text(record.get("status")) or DEFAULT_STATUS,
        "owner": _as_text(record.get("owner")) or DEFAULT_OWNER,
        "name": _as_text(record.get("name")),
        "phone": _as_text(record.get("phone")),
        "email": _as_text(record.get("email")),
        "company": _as_text(record.get("company")),
        "client_type": _as_text(record.get("client_type")),
        "has_website": _as_text(record.get("has_website")),
        "employees": _as_text(record.get("employees")),
        "data_channels": json.dumps(_as_list(record.get("data_channels")), ensure_ascii=False),
        "lead_type": _as_text(record.get("lead_type")),
        "niche": _as_text(record.get("niche")),
        "product": _as_text(record.get("product")),
        "urgency": _as_text(record.get("urgency")),
        "confidence": _as_text(record.get("confidence")),
        "needs_human": 1 if record.get("needs_human") else 0,
        "human_reason": _as_text(record.get("human_reason")),
        "summary": _as_text(record.get("summary")),
        "next_step": _as_text(record.get("next_step")),
        "missing_data": json.dumps(_as_list(record.get("missing_data")), ensure_ascii=False),
        "reply_draft": _as_text(record.get("reply_draft")),
        "anonymized_text": _as_text(record.get("anonymized_text")),
        "anonymization_log": _as_text(record.get("anonymization_log")),
        "request_key": request_key,
    }


def _lead_row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["data_channels"] = _load_list(item.get("data_channels"))
    item["missing_data"] = _load_list(item.get("missing_data"))
    item["needs_human"] = bool(item.get("needs_human"))
    return item


def _notification_row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["is_read"] = bool(item.get("is_read"))
    return item


def save_lead(
    record: Mapping[str, Any],
    *,
    request_key: str | None = None,
    path: str | Path | None = None,
) -> int:
    """Сохраняет заявку и уведомление. При повторном request_key возвращает старый id."""
    values = _lead_values(record, request_key)
    notification = _as_text(record.get("notification"))

    with _connect(path) as connection:
        if request_key:
            existing = connection.execute(
                "SELECT id FROM leads WHERE request_key = ?", (request_key,)
            ).fetchone()
            if existing is not None:
                return int(existing["id"])

        cursor = connection.execute(INSERT_LEAD_SQL, values)
        lead_id = int(cursor.lastrowid or 0)
        if notification:
            connection.execute(
                INSERT_NOTIFICATION_SQL,
                (lead_id, values["created_at"], f"Заявка №{lead_id}. {notification}"),
            )
        logger.info("lead_saved id=%s", lead_id)
        return lead_id


def list_leads(limit: int = 20, *, path: str | Path | None = None) -> list[dict[str, Any]]:
    with _connect(path) as connection:
        rows = connection.execute(SELECT_LEADS_SQL, (limit,)).fetchall()
    return [_lead_row(row) for row in rows]


def log_processing(entry: Mapping[str, Any], *, path: str | Path | None = None) -> int:
    """Пишет запись журнала обработки (аудит): вход + выход/ошибка + статус."""
    output = entry.get("output_json")
    if output is not None and not isinstance(output, str):
        output = json.dumps(output, ensure_ascii=False)
    values = {
        "created_at": _as_text(entry.get("created_at")) or _now(),
        "request_key": _as_text(entry.get("request_key")) or None,
        # В журнал попадает анонимизированный текст: оригинал с ПДн нигде не хранится.
        "input_text": _as_text(entry.get("input_text")),
        "output_json": output,
        "error": _as_text(entry.get("error")) or None,
        "status": _as_text(entry.get("status")) or "ok",
        "duration_ms": int(entry["duration_ms"]) if entry.get("duration_ms") is not None else None,
    }
    with _connect(path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO processing_log
                (created_at, request_key, input_text, output_json, error, status, duration_ms)
            VALUES
                (:created_at, :request_key, :input_text, :output_json, :error, :status, :duration_ms)
            """,
            values,
        )
        logger.info("processing_log_saved id=%s status=%s", cursor.lastrowid, values["status"])
        return int(cursor.lastrowid or 0)


def _log_row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    raw_output = item.get("output_json")
    if raw_output:
        try:
            item["output"] = json.loads(raw_output)
        except (TypeError, json.JSONDecodeError):
            item["output"] = None
    else:
        item["output"] = None
    return item


def list_processing_log(
    limit: int = 20, *, path: str | Path | None = None
) -> list[dict[str, Any]]:
    """Журнал обработки: вход (анонимизированный) + результат/ошибка + статус."""
    with _connect(path) as connection:
        rows = connection.execute(SELECT_LOG_SQL, (limit,)).fetchall()
    return [_log_row(row) for row in rows]


def count_leads(*, path: str | Path | None = None) -> int:
    with _connect(path) as connection:
        row = connection.execute("SELECT COUNT(*) AS total FROM leads").fetchone()
    return int(row["total"]) if row is not None else 0


def list_notifications(
    *,
    unread_only: bool = False,
    limit: int = 10,
    path: str | Path | None = None,
) -> list[dict[str, Any]]:
    sql = SELECT_UNREAD_NOTIFICATIONS_SQL if unread_only else SELECT_NOTIFICATIONS_SQL
    with _connect(path) as connection:
        rows = connection.execute(sql, (limit,)).fetchall()
    return [_notification_row(row) for row in rows]


def count_unread_notifications(*, path: str | Path | None = None) -> int:
    with _connect(path) as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM notifications WHERE is_read = 0"
        ).fetchone()
    return int(row["total"]) if row is not None else 0


def mark_notifications_read(
    ids: Iterable[int] | None = None,
    *,
    path: str | Path | None = None,
) -> int:
    with _connect(path) as connection:
        if ids is None:
            cursor = connection.execute("UPDATE notifications SET is_read = 1 WHERE is_read = 0")
            return cursor.rowcount
        id_list = [int(item) for item in ids]
        if not id_list:
            return 0
        before = connection.total_changes
        connection.executemany(
            "UPDATE notifications SET is_read = 1 WHERE id = ? AND is_read = 0",
            ((item,) for item in id_list),
        )
        return connection.total_changes - before


def _csv_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text.startswith(DANGEROUS_PREFIXES):
        return "'" + text
    return text


def _csv_row(item: Mapping[str, Any]) -> list[str]:
    return [
        _csv_cell(item["id"]),
        _csv_cell(format_datetime(item["created_at"])),
        _csv_cell(item["status"]),
        _csv_cell(item["owner"]),
        _csv_cell(item["name"]),
        _csv_cell(item["phone"]),
        _csv_cell(item["email"]),
        _csv_cell(item["company"]),
        _csv_cell(item["client_type"]),
        _csv_cell(item["has_website"]),
        _csv_cell(item["employees"]),
        _csv_cell(", ".join(item["data_channels"])),
        _csv_cell(LEAD_TYPE_LABELS.get(item["lead_type"], item["lead_type"])),
        _csv_cell(NICHE_LABELS.get(item["niche"], item["niche"])),
        _csv_cell(PRODUCT_LABELS.get(item["product"], item["product"])),
        _csv_cell(URGENCY_LABELS.get(item["urgency"], item["urgency"])),
        _csv_cell("Да" if item["needs_human"] else "Нет"),
        _csv_cell(item["human_reason"]),
        _csv_cell(item["summary"]),
        _csv_cell(item["next_step"]),
        _csv_cell("; ".join(item["missing_data"])),
        _csv_cell(item["reply_draft"]),
        _csv_cell(item["anonymized_text"]),
        _csv_cell(display_anonymization_log(item.get("anonymization_log"))),
    ]


def export_csv(*, path: str | Path | None = None, limit: int | None = None) -> str:
    """Готовит CSV всех заявок: UTF-8 с BOM, разделитель — точка с запятой."""
    with _connect(path) as connection:
        if limit is None:
            rows = connection.execute(SELECT_ALL_LEADS_SQL).fetchall()
        else:
            rows = connection.execute(SELECT_LEADS_SQL, (limit,)).fetchall()

    buffer = io.StringIO()
    buffer.write(CSV_BOM)
    writer = csv.writer(buffer, delimiter=CSV_DELIMITER, lineterminator="\r\n")
    writer.writerow(CSV_HEADERS)
    for row in rows:
        writer.writerow(_csv_row(_lead_row(row)))
    return buffer.getvalue()
