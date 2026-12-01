"""Прогон тестовых заявок через работающий сервис.

Запуск (сервис должен быть поднят):
    python scripts/batch_ingest.py --dir inputs --url http://127.0.0.1:8000

По каждой заявке печатает категорию, уверенность, приоритет и признак эскалации.
Все обработки попадают в базу leads.db и журнал processing_log.
"""

import argparse
import json
import sys
from pathlib import Path

import httpx

REQUIRED_KEYS = ("category", "summary", "priority", "next_action", "fields", "confidence", "escalate")


def main() -> int:
    parser = argparse.ArgumentParser(description="Прогон входов из папки через POST /ingest")
    parser.add_argument("--dir", default="inputs", help="Папка с JSON-заявками")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Адрес сервиса")
    args = parser.parse_args()

    folder = Path(args.dir)
    files = sorted(folder.glob("*.json"))
    if not files:
        print(f"В папке {folder} нет JSON-файлов")
        return 1

    failures = 0
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        try:
            response = httpx.post(f"{args.url}/ingest", json=payload, timeout=120)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            failures += 1
            print(f"{path.name}: ОШИБКА {type(exc).__name__}: {exc}")
            continue

        missing = [key for key in REQUIRED_KEYS if key not in data]
        if missing:
            failures += 1
            print(f"{path.name}: нет ключей {', '.join(missing)}")
            continue

        meta = data.get("meta", {})
        if meta.get("status") == "error":
            failures += 1
        print(
            f"{path.name}: category={data['category']} confidence={data['confidence']} "
            f"priority={data['priority']} escalate={data['escalate']} "
            f"status={meta.get('status')} journal_id={meta.get('journal_id')}"
        )

    print(f"\nГотово: {len(files) - failures}/{len(files)} успешно, ошибок: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
