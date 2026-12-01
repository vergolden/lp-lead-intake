import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from models import KeyData, LeadResult  # noqa: E402


@pytest.fixture
def tmp_db(monkeypatch, tmp_path):
    """Перенаправляет базу заявок во временную папку на время теста."""
    db_path = tmp_path / "test_leads.db"
    monkeypatch.setenv("LEADS_DB_PATH", str(db_path))
    return db_path


def make_result(**overrides) -> LeadResult:
    """Корректный LeadResult по умолчанию; переопределения - через аргументы."""
    base = dict(
        company="Компания",
        summary="Клиенту нужны документы по персональным данным",
        category="разработка_документов",
        lead_type="целевой",
        niche="beauty",
        product="Пакет для beauty",
        key_data=KeyData(
            client_type="ИП",
            has_website="да",
            employees="есть (3)",
            data_channels=["онлайн-форма", "WhatsApp"],
        ),
        missing_data=[],
        urgency="обычная",
        confidence="high",
        next_step="Ответить клиенту и предложить пакет",
        reply_draft="Здравствуйте, Иван! Пакет документов для ИП без сотрудников - 5000 руб.",
        needs_human=False,
        human_reason="не требуется",
    )
    base.update(overrides)
    return LeadResult.model_validate(base)
