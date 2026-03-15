SHELL := /bin/bash

.PHONY: uv-install sync test run load-hitl webhook-set webhook-info webhook-delete

uv-install:
	@./scripts/bootstrap_uv.sh --install-only

sync:
	@./scripts/bootstrap_uv.sh

test:
	@uv run pytest tests/ -v --asyncio-mode=auto -s

run:
	@uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

load-hitl:
	@uv run python scripts/load_test_hitl.py --unique-actions 200 --duplicate-requests 100 --concurrency 40 --delay-ms 10

webhook-set:
	@./scripts/telegram_webhook.sh set "$(WEBHOOK_PUBLIC_URL)"

webhook-info:
	@./scripts/telegram_webhook.sh info

webhook-delete:
	@./scripts/telegram_webhook.sh delete
