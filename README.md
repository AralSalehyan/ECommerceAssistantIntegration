# Shopify Ops Copilot

Internal operations assistant for Shopify stores, exposed through a Telegram bot.

The app receives a Telegram message, decides whether it can answer directly or needs a tool, then calls Shopify and replies back to Telegram. It supports two Telegram ingress modes:

- `webhook`: Telegram sends updates to your public HTTPS `/webhook`
- `polling`: the local app fetches updates from Telegram using `getUpdates`

## What This Repo Does

Main capabilities:

- Daily sales summary
- Order status lookup
- Product search
- Shipping address update with human-in-the-loop confirmation

Main runtime flow:

1. Telegram message arrives through webhook or polling
2. The app verifies sender authorization using `ADMIN_CHAT_IDS`
3. `MiniMax` decides whether to call a tool
4. Shopify adapter executes the required query or mutation
5. The app sends the response back through Telegram

Core code locations:

- App startup: [`app/application.py`](/mnt/c/Users/arals/Desktop/shopifyIntegrationv2/app/application.py)
- HTTP webhook route: [`app/webhook_router.py`](/mnt/c/Users/arals/Desktop/shopifyIntegrationv2/app/webhook_router.py)
- Shared message execution: [`app/message_processor.py`](/mnt/c/Users/arals/Desktop/shopifyIntegrationv2/app/message_processor.py)
- LLM orchestration: [`app/core/orchestrator.py`](/mnt/c/Users/arals/Desktop/shopifyIntegrationv2/app/core/orchestrator.py)
- Shopify adapter: [`app/adapters/commerce/shopify_graphql.py`](/mnt/c/Users/arals/Desktop/shopifyIntegrationv2/app/adapters/commerce/shopify_graphql.py)
- Telegram polling worker: [`app/telegram_polling.py`](/mnt/c/Users/arals/Desktop/shopifyIntegrationv2/app/telegram_polling.py)

## Requirements

- Python `3.11+`
- WSL/Linux shell is the default workflow assumed by this repo
- A Telegram bot token from BotFather
- A MiniMax API key
- A Shopify app installed on the target store with correct scopes

Optional:

- Redis if you want `STATE_BACKEND=redis`
- Public HTTPS URL only if you use `TELEGRAM_INGRESS_MODE=webhook`

## Setup

### 1. Install dependencies

Recommended:

```bash
./scripts/bootstrap_uv.sh
```

If `uv` is already installed:

```bash
uv sync --extra dev
```

### 2. Create local env file

```bash
cp .env.example .env
```

Fill `.env` with real credentials. Do not commit `.env`.

### 3. Required `.env` fields

Minimum working set for Shopify + Telegram + MiniMax:

```env
COMMERCE_BACKEND=shopify
MESSAGING_BACKEND=telegram

SHOPIFY_STORE_DOMAIN=yourstore.myshopify.com
SHOPIFY_AUTH_MODE=oauth
SHOPIFY_OAUTH_CLIENT_ID=
SHOPIFY_OAUTH_CLIENT_SECRET=

MINIMAX_API_KEY=
MINIMAX_MODEL=MiniMax-M2.1
MINIMAX_BASE_URL=https://api.minimax.io/v1

TELEGRAM_BOT_TOKEN=
TELEGRAM_SECRET_TOKEN=
ADMIN_CHAT_IDS=123456789

TELEGRAM_INGRESS_MODE=polling
```

Notes:

- `ADMIN_CHAT_IDS` must contain your Telegram user/chat id, otherwise the bot rejects your messages.
- For Shopify OAuth, this app supports client-credentials token bootstrap. `SHOPIFY_OAUTH_REFRESH_TOKEN` may be blank.
- `SHOPIFY_STORE_DOMAIN` must be full domain, for example `yourstore.myshopify.com`.

## Shopify Setup

Your Shopify app must be installed on the target store and have the scopes required by the features you want to use.

Recommended scopes:

- `read_orders`
- `read_products`
- `write_orders` only if you plan to apply address updates

After changing scopes:

1. Publish the app version in Shopify Dev Dashboard
2. Reinstall or re-authorize the app on the store
3. Request a fresh token and confirm returned scope includes `read_orders`

## Telegram Modes

### Polling mode

Best for local development. No tunnel or domain is required.

Set:

```env
TELEGRAM_INGRESS_MODE=polling
```

Run:

```bash
cd /mnt/c/Users/arals/Desktop/shopifyIntegrationv2
source .venv/bin/activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Important behavior:

- Polling mode automatically deletes Telegram webhook on startup
- Keep the process running while you chat with the bot

### Webhook mode

Best for production or always-on deployments.

Set:

```env
TELEGRAM_INGRESS_MODE=webhook
WEBHOOK_PUBLIC_URL=https://your-public-url.example.com
```

Run server:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then register webhook:

```bash
./scripts/telegram_webhook.sh set "$WEBHOOK_PUBLIC_URL"
./scripts/telegram_webhook.sh info
```

## Running Tests

```bash
uv run pytest tests/ -q --asyncio-mode=auto -s
```

## Makefile Shortcuts

Available commands from [`Makefile`](/mnt/c/Users/arals/Desktop/shopifyIntegrationv2/Makefile):

- `make sync`
- `make test`
- `make run`
- `make webhook-set`
- `make webhook-info`
- `make webhook-delete`
- `make load-hitl`

## GitHub Safety Checklist

Before pushing:

1. Make sure `.env` is not tracked.
2. Make sure no real tokens were copied into `.env.example`, docs, or source files.
3. Run a secret scan over the repo.
4. Rotate any token that was ever pasted into chat, terminal history, or committed accidentally.

Quick checks:

```bash
git status --ignored
git ls-files .env
rg -n --hidden 'TELEGRAM_BOT_TOKEN=|TELEGRAM_SECRET_TOKEN=|MINIMAX_API_KEY=|SHOPIFY_OAUTH_CLIENT_SECRET=' .
```

If `.env` was ever added to git:

```bash
git rm --cached .env
```

If a real secret was ever committed, removing the file is not enough. Rewrite history or rotate the secret.

## Files Intentionally Ignored

Current `.gitignore` excludes common sensitive/local-only artifacts:

- `.env` and `.env.*` except `.env.example`
- `.venv/`
- logs and audit logs
- local planning/automation folders (`.planning/`, `.codex/`)
- local `cloudflared` binary at `scripts/cloudflared`

## Production Notes

For a stable production deployment, use webhook mode behind a fixed HTTPS URL. Polling is fine for local development, testing, and single-operator usage, but it is not the right scaling model for a permanent service.

## Troubleshooting

If the bot does not reply:

- Check that `ADMIN_CHAT_IDS` contains your Telegram id
- Check that `MINIMAX_API_KEY` is valid
- Check that Shopify app scopes include `read_orders`
- In webhook mode, verify `getWebhookInfo`
- In polling mode, ensure webhook is empty and the local server process is still running

If order status or sales fail:

- Re-check Shopify app installation on the target store
- Re-check returned OAuth token scopes
- Confirm `.env` points to the intended Shopify app credentials
