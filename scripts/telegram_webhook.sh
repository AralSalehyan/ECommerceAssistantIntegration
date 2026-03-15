#!/usr/bin/env bash
set -euo pipefail

CMD="${1:-}"
BASE_URL_ARG="${2:-}"
ENV_FILE="${ENV_FILE:-.env}"

usage() {
  cat <<'EOF'
Usage:
  scripts/telegram_webhook.sh set [PUBLIC_BASE_URL]
  scripts/telegram_webhook.sh info
  scripts/telegram_webhook.sh delete

Env:
  ENV_FILE            Path to env file (default: .env)
  TELEGRAM_BOT_TOKEN  Required for all commands
  TELEGRAM_SECRET_TOKEN Required for 'set'
  WEBHOOK_PUBLIC_URL  Optional fallback for 'set' when PUBLIC_BASE_URL arg is omitted
EOF
}

if [[ -z "${CMD}" ]]; then
  usage
  exit 1
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "error: env file not found: ${ENV_FILE}" >&2
  exit 1
fi

set -a
source "${ENV_FILE}"
set +a

if [[ -z "${TELEGRAM_BOT_TOKEN:-}" ]]; then
  echo "error: TELEGRAM_BOT_TOKEN is missing in ${ENV_FILE}" >&2
  exit 1
fi

base_api="https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}"

case "${CMD}" in
  set)
    webhook_base_url="${BASE_URL_ARG:-${WEBHOOK_PUBLIC_URL:-}}"
    if [[ -z "${webhook_base_url}" ]]; then
      echo "error: provide PUBLIC_BASE_URL arg or WEBHOOK_PUBLIC_URL in ${ENV_FILE}" >&2
      exit 1
    fi
    if [[ -z "${TELEGRAM_SECRET_TOKEN:-}" ]]; then
      echo "error: TELEGRAM_SECRET_TOKEN is missing in ${ENV_FILE}" >&2
      exit 1
    fi
    webhook_url="${webhook_base_url%/}/webhook"
    curl -sS -X POST "${base_api}/setWebhook" \
      --data-urlencode "url=${webhook_url}" \
      --data-urlencode "secret_token=${TELEGRAM_SECRET_TOKEN}"
    echo
    ;;
  info)
    curl -sS "${base_api}/getWebhookInfo"
    echo
    ;;
  delete)
    curl -sS -X POST "${base_api}/deleteWebhook"
    echo
    ;;
  *)
    usage
    exit 1
    ;;
esac
