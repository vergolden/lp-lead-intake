#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CERT_DIR="certs"
ROOT_FILE="$CERT_DIR/russian_trusted_root_ca_pem.crt"
SUB_FILE="$CERT_DIR/russian_trusted_sub_ca_pem.crt"
BUNDLE_FILE="$CERT_DIR/ca_bundle.pem"
ROOT_URL="https://gu-st.ru/content/lending/russian_trusted_root_ca_pem.crt"
SUB_URL="https://gu-st.ru/content/lending/russian_trusted_sub_ca_pem.crt"

PYTHON_BIN="${PYTHON_BIN:-python3}"

mkdir -p "$CERT_DIR"

if [ ! -f "$ROOT_FILE" ]; then
  echo "Скачиваю корневой сертификат Минцифры..."
  curl -fsSL --max-time 60 "$ROOT_URL" -o "$ROOT_FILE"
else
  echo "Корневой сертификат уже скачан: $ROOT_FILE"
fi

if [ ! -f "$SUB_FILE" ]; then
  echo "Скачиваю выпускающий сертификат Минцифры..."
  curl -fsSL --max-time 60 "$SUB_URL" -o "$SUB_FILE"
else
  echo "Выпускающий сертификат уже скачан: $SUB_FILE"
fi

if ! grep -q "BEGIN CERTIFICATE" "$ROOT_FILE"; then
  echo "Ошибка: корневой сертификат не в формате PEM. Удалите $ROOT_FILE и повторите."
  exit 1
fi

if ! grep -q "BEGIN CERTIFICATE" "$SUB_FILE"; then
  echo "Ошибка: выпускающий сертификат не в формате PEM. Удалите $SUB_FILE и повторите."
  exit 1
fi

if ! "$PYTHON_BIN" -c "import certifi" >/dev/null 2>&1; then
  echo "Не найден пакет certifi."
  echo "Активируйте виртуальное окружение: source .venv/bin/activate"
  echo "Затем повторите: bash scripts/setup_cert.sh"
  exit 1
fi

{
  cat "$("$PYTHON_BIN" -m certifi)"
  printf "\n"
  cat "$ROOT_FILE"
  printf "\n"
  cat "$SUB_FILE"
  printf "\n"
} > "$BUNDLE_FILE"

echo "Готово. Собран набор сертификатов: $BUNDLE_FILE"
echo "Перезапустите приложение, если оно уже запущено."
