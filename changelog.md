# Changelog

## 2026-02-23

### Implemented PLAN.md (Milestone A baseline)

- Bootstrapped full project structure under `app/` and `tests/`.
- Added environment and dependency files:
  - `.env.example`
  - `requirements.txt`
  - `pyproject.toml`

### Configuration and DI

- Added `app/config.py` with centralized settings loading and typed parsing of `ADMIN_CHAT_IDS`.
- Added `app/container.py` with backend wiring for:
  - Commerce: Shopify + Shopware stub branch
  - Messaging: Telegram + Slack stub branch
  - State: Memory + Redis
  - Audit logger + tool registry + orchestrator wiring
- Added single-worker enforcement for memory state backend via `WEB_CONCURRENCY` guard.

### Core Modules

- Added `app/core/pii.py`:
  - `mask_name`
  - `mask_address`
  - `mask_postal_for_audit`
  - `strip_contact_fields`
  - `redact_order_status`
- Added state layer:
  - `app/core/state/base.py`
  - `app/core/state/memory.py`
  - `app/core/state/redis.py`
- Added HITL flow in `app/core/hitl.py`:
  - action staging
  - confirm parsing and validation
  - idempotency checks
  - execution result mapping
  - audit writes on success/failure
- Added tool registry in `app/core/tool_registry.py` with capability-based tool exposure.
- Added generic tool dispatch in `app/core/tools.py`.
- Added MiniMax-compatible orchestrator in `app/core/orchestrator.py`:
  - tool-call loop
  - tool dispatch
  - `<think>...</think>` stripping
  - unknown-tool fallback
- Added audit logger in `app/core/audit.py`:
  - masked mode writes
  - date/size rotation
  - retention purge
  - encrypted mode `NotImplementedError` stub
- Added encrypted audit design stub doc:
  - `docs/encrypted-audit.md`
- Added `app/core/system_prompt.py` and `app/core/errors.py`.

### Adapters

- Added auth adapters:
  - `app/adapters/auth/base.py`
  - `app/adapters/auth/shopify_static_token.py`
  - `app/adapters/auth/shopify_oauth.py` (stub)
- Added messaging adapters:
  - `app/adapters/messaging/base.py`
  - `app/adapters/messaging/telegram.py`
  - `app/adapters/messaging/slack.py` (stub)
- Added commerce adapters:
  - `app/adapters/commerce/base.py`
  - `app/adapters/commerce/shopify_graphql.py`
  - `app/adapters/commerce/shopify_queries.py`
  - `app/adapters/commerce/shopify_mutations.py`
  - `app/adapters/commerce/shopware.py` (stub)

### API Entry

- Added `app/main.py` FastAPI webhook flow:
  - signature verification before payload handling
  - whitelist enforcement via `ADMIN_CHAT_IDS`
  - `CONFIRM` bypass path through HITL confirmation
  - non-confirm path through orchestrator

### Tests

- Added test suite files:
  - `tests/conftest.py`
  - `tests/test_pii.py`
  - `tests/test_hitl.py`
  - `tests/test_tool_registry.py`
  - `tests/test_state_memory.py`
  - `tests/test_state_redis.py`
  - `tests/test_audit.py`
  - `tests/test_shopify_adapter.py`
  - `tests/test_webhook_security.py`
- Adjusted webhook security tests to monkeypatch startup container builder for deterministic behavior.

### Verification Status

- Ran syntax validation successfully:
  - `python3 -m compileall app tests`
- Could not run `pytest` in this environment because Python packaging tools are missing:
  - `pytest` command not found
  - `python3 -m pytest` unavailable (`No module named pytest`)
  - `python3 -m pip` unavailable (`No module named pip`)
- This limitation was resolved later in the same day by migrating to `uv` (see Post-upgrade Verification).

### Package Manager Upgrade

- Chosen package manager: `uv`.
- Migrated dependency source of truth into `pyproject.toml`:
  - runtime dependencies in `[project.dependencies]`
  - dev dependencies in `[project.optional-dependencies].dev`
  - added build backend via `hatchling`
  - set `[tool.uv].package = false` for app-style (non-packaged) project sync
- Added developer workflows:
  - `Makefile` targets: `uv-install`, `sync`, `test`, `run`
  - `scripts/bootstrap_uv.sh` to install `uv` (if missing) and run `uv sync --extra dev`
- Added `.gitignore` entries for `.venv`, caches, and local `.env`.
- Generated `uv.lock`.
- Fixed test double header handling in `tests/test_webhook_security.py` for FastAPI-lowercased header keys.

### Post-upgrade Verification

- Installed `uv` successfully (`uv 0.10.4`).
- Synced environment with `uv sync --extra dev`.
- Ran tests successfully with:
  - `uv run pytest tests/ -v --asyncio-mode=auto -s`
  - Result: `24 passed`

### Continued Implementation (Milestone C hardening)

- Added webhook rate-limit setting:
  - `WEBHOOK_RATE_LIMIT` in `.env.example`
  - `webhook_rate_limit` in `app/config.py`
- Added rate limiting in `app/main.py` using `slowapi`:
  - Limiter setup
  - `/webhook` limit decorator with dynamic settings value
  - explicit 429 handler with structured log event
- Added request correlation IDs in `app/main.py`:
  - middleware creates or preserves `X-Request-ID`
  - response includes `X-Request-ID`
- Added structured JSON logging helper in `app/core/logging_utils.py`.
- Added structured webhook log events for:
  - invalid signature
  - unauthorized chat
  - Shopify API error
  - unhandled error
  - successful processing
- Added Shopify retry/backoff in `app/adapters/commerce/shopify_graphql.py` with `tenacity`:
  - retry attempts: 3
  - exponential backoff
  - retry conditions: timeout/network, HTTP 429, HTTP 5xx
  - non-retry for HTTP 4xx (except 429)
- Added tests:
  - correlation-id header behavior in `tests/test_webhook_security.py`
  - retryability classification in `tests/test_shopify_adapter.py`

### Continued Verification

- Ran test suite after hardening changes:
  - `uv run pytest tests/ -v --asyncio-mode=auto -s`
  - Result: `28 passed`

### Continued Implementation (stability + architecture guardrails)

- Replaced deprecated startup hook in `app/main.py`:
  - migrated from `@app.on_event("startup")` to FastAPI lifespan handler
  - preserves startup container wiring and audit retention purge behavior
- Hardened HITL confirmation execution in `app/core/hitl.py`:
  - added per-`action_id` async lock to serialize concurrent confirmations
  - prevents duplicate execution under concurrent `CONFIRM` requests
  - aligned idempotency behavior so repeated confirmations return:
    - `"This action was already executed."`
- Strengthened core-adapter boundary:
  - refactored `app/core/pii.py` to return plain masked dict for order status redaction
  - adapter now constructs `OrderStatus` in `app/adapters/commerce/shopify_graphql.py`
  - refactored `app/core/tool_registry.py` to use string capability keys and normalize enum/string input
  - removed direct imports from `app.adapters` inside `app/core`

### New Tests Added

- `tests/test_core_import_boundaries.py`
  - enforces that `app/core` does not import `app.adapters`
- `tests/test_hitl.py`
  - added sequential idempotency test for repeated confirm
  - added concurrent confirm test proving single execution under contention

### Verification (latest)

- Ran full suite after these changes:
  - `uv run pytest tests/ -v --asyncio-mode=auto -s`
  - Result: `31 passed`

### Continued Implementation (rate-limit test + HITL load tooling)

- Added webhook rate-limit security test in `tests/test_webhook_security.py`:
  - validates second request is `429` when `WEBHOOK_RATE_LIMIT=1/minute`
  - validates structured rate-limit response payload and correlation-id response header
  - safely resets limiter in-memory storage between test runs
- Added HITL concurrency/load benchmarking script:
  - `scripts/load_test_hitl.py`
  - benchmarks two scenarios:
    - unique staged action confirmations under concurrency
    - duplicate confirm storm against the same `action_id` (idempotency stress)
  - reports request counts, success/duplicate outcomes, commerce-call counts, duration, and throughput
- Updated `Makefile`:
  - added `load-hitl` target to run the benchmark script with default parameters

### Verification (latest)

- Ran full suite after new test additions:
  - `uv run pytest tests/ -v --asyncio-mode=auto -s`
  - Result: `32 passed`
- Ran load benchmark sample:
  - `uv run python scripts/load_test_hitl.py --unique-actions 80 --duplicate-requests 40 --concurrency 20 --delay-ms 5`
  - observed duplicate benchmark behavior: 1 success, 39 already-executed, 1 commerce call (idempotency intact)

### Continued Implementation (Milestone B portability proof)

- Replaced `ShopwareAdapter` stub with functional read-only implementation in `app/adapters/commerce/shopware.py`:
  - supports `DAILY_SALES` and `ORDER_STATUS`
  - uses Shopware Admin API search endpoint (`/api/search/order`)
  - parses revenue/order-count/currency for daily sales
  - parses order financial + fulfillment statuses from transaction/delivery state machine data
  - unsupported operations (`search_products`, `stage_address_update`, `execute_address_update`) now raise `CapabilityNotSupported`
- Added Shopware config wiring:
  - `app/config.py`: `shopware_base_url`, `shopware_access_token`, `shopware_default_currency`
  - `.env.example`: `SHOPWARE_BASE_URL`, `SHOPWARE_ACCESS_TOKEN`, `SHOPWARE_DEFAULT_CURRENCY`
  - `app/container.py`: real Shopware adapter construction from settings
- Added portability-focused tests:
  - `tests/test_shopware_adapter.py` (daily sales parsing, order status parsing, unsupported capability guard)
  - `tests/test_container.py` (Shopware backend exposes only read-only tools via tool registry)

### Verification (latest)

- Ran full suite after Shopware implementation:
  - `uv run pytest tests/ -v --asyncio-mode=auto -s`
  - Result: `36 passed`

### Continued Implementation (distributed idempotency hardening)

- Extended state contract in `app/core/state/base.py`:
  - added `try_mark_executed(action_id, ttl_seconds)` for atomic execution claim
  - added `unmark_executed(action_id)` for rollback on failed execution
- Updated `MemoryStateBackend` in `app/core/state/memory.py`:
  - added async lock around executed-marker operations
  - implemented `try_mark_executed` and `unmark_executed`
  - retained TTL cleanup behavior for executed markers
- Updated `RedisStateBackend` in `app/core/state/redis.py`:
  - implemented atomic claim with `SET ... NX EX ...` via `try_mark_executed`
  - implemented rollback with `DEL` via `unmark_executed`
- Updated HITL confirm flow in `app/core/hitl.py`:
  - uses `try_mark_executed` before calling commerce execution
  - rolls back execution marker on exception or business failure
  - preserves idempotent duplicate-confirm behavior on successful execution
- Updated test fixtures and tests:
  - `tests/conftest.py` updated dummy state with new methods
  - `tests/test_state_memory.py` covers claim/double-claim/unmark lifecycle
  - `tests/test_state_redis.py` covers atomic claim semantics and rollback behavior
  - `tests/test_hitl.py` added retry-after-failure test proving unmark rollback

### Verification (latest)

- Ran full suite after idempotency hardening:
  - `uv run pytest tests/ -v --asyncio-mode=auto -s`
  - Result: `37 passed`

### Continued Implementation (requested: 1, 4, 5, 6)

- Item 1: Thin `app/main.py` via router/app extraction
  - Added `app/webhook_router.py` with webhook endpoint logic.
  - Added `app/application.py` app factory + lifespan + middleware + exception handler.
  - Simplified `app/main.py` to a thin export-only module:
    - `from app.application import app, limiter`
  - Updated webhook tests to patch startup dependency at `app.application.build_container`.

- Item 4: Implemented Shopify OAuth auth provider (removed stub)
  - Replaced `app/adapters/auth/shopify_oauth.py` with working implementation:
    - token caching
    - expiry-aware refresh
    - refresh-token exchange via Shopify OAuth endpoint
    - async lock for concurrent refresh protection
  - Added new Shopify auth settings in `app/config.py` and `.env.example`:
    - `SHOPIFY_AUTH_MODE` (`static|oauth`)
    - OAuth client/secret/refresh/access/token-endpoint/expiry fields
  - Updated `app/container.py` to support both static-token and OAuth auth modes.
  - Added tests in `tests/test_shopify_oauth_auth.py`.

- Item 5: Implemented encrypted audit mode (removed runtime stub behavior)
  - Updated `app/core/audit.py`:
    - supports `AUDIT_LOG_MODE=encrypted`
    - requires valid `AUDIT_ENCRYPTION_KEY` (Fernet)
    - encrypts each log line before write
    - adds `decrypt_line(...)` helper for controlled validation/debug
  - Added `AUDIT_ENCRYPTION_KEY` to settings and `.env.example`.
  - Updated documentation in `docs/encrypted-audit.md`.
  - Added encrypted audit test coverage in `tests/test_audit.py`.

- Item 6: Resolved drift items
  - Postal masking aligned to 3 trailing chars:
    - `app/core/pii.py` now returns `****{postal[-3:]}`.
    - Updated tests accordingly.
  - Dependency spec alignment:
    - `requirements.txt` aligned with `pyproject.toml` for `redis` (no mismatch).
    - Added `cryptography` to both dependency sets for encrypted audit mode.
    - Regenerated environment/lock via `uv sync --extra dev` (`uv.lock` updated).

### Verification (latest)

- Ran full suite after requested implementation set:
  - `uv run pytest tests/ -v --asyncio-mode=auto -s`
  - Result: `41 passed`

### Continued Implementation (OAuth bootstrap with only client credentials)

- Updated `app/adapters/auth/shopify_oauth.py` to support both token grant modes:
  - `refresh_token` grant when refresh token exists
  - `client_credentials` grant bootstrap when refresh token is missing
- OAuth token requests now use form-encoded payload (`application/x-www-form-urlencoded`) per Shopify docs.
- OAuth adapter now stores returned `refresh_token` when provided by token response.
- Updated `.env.example` comments to clarify:
  - `SHOPIFY_OAUTH_REFRESH_TOKEN` is optional
  - client credentials can bootstrap token acquisition
  - endpoint default behavior remains automatic
- Added OAuth bootstrap coverage in `tests/test_shopify_oauth_auth.py`.

### Config Robustness

- Updated `app/config.py` so `ADMIN_CHAT_IDS` accepts comma-separated values reliably from `.env`
  using `NoDecode` + existing custom parser (prevents dotenv JSON parsing errors).

### Verification (latest)

- Ran full suite after OAuth bootstrap + config parsing updates:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `42 passed`

### Continued Implementation (webhook-only operations workflow)

- Added Telegram webhook management script:
  - `scripts/telegram_webhook.sh`
  - Commands:
    - `set [PUBLIC_BASE_URL]`
    - `info`
    - `delete`
  - Reads credentials from `.env` (or `ENV_FILE` override)
  - Uses `TELEGRAM_SECRET_TOKEN` for secure webhook setup
- Added Makefile targets:
  - `webhook-set` (supports `WEBHOOK_PUBLIC_URL=...` override)
  - `webhook-info`
  - `webhook-delete`
- Added `WEBHOOK_PUBLIC_URL` example to `.env.example` for easier setup.

### Verification (latest)

- Shell syntax check:
  - `bash -n scripts/telegram_webhook.sh`
- Test suite:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `42 passed`

## 2026-02-26

### Continued Implementation (MiniMax endpoint correction)

- Corrected MiniMax base URL defaults from `https://api.minimax.chat/v1` to
  `https://api.minimax.io/v1`:
  - `app/config.py`
  - `.env.example`
- Updated local runtime config in `.env` to use `https://api.minimax.io/v1`
  so live webhook traffic can authenticate with the current MiniMax API key format.

### Verification (latest)

- Direct API probe with current key:
  - `https://api.minimax.chat/v1/chat/completions` => `401 invalid api key (2049)`
  - `https://api.minimax.io/v1/chat/completions` => `200`

### Continued Implementation (Telegram delivery hardening)

- Hardened Telegram message send path in `app/adapters/messaging/telegram.py`:
  - first attempt uses `parse_mode=HTML`
  - on Telegram `400` (entity parse failure), retries once as plain text (no parse mode)
- Added tests in `tests/test_telegram_adapter.py`:
  - fallback retry path on `400`
  - single-request success path when HTML parse succeeds

### Verification (latest)

- Full test suite:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `45 passed`

### Continued Implementation (empty/oversize Telegram message guard)

- Hardened `app/adapters/messaging/telegram.py` further:
  - ensures outbound text is never empty (fallback text used)
  - truncates outbound messages to Telegram's 4096-char limit
  - keeps HTML-first + plain-text fallback behavior
- Extended `tests/test_telegram_adapter.py` with:
  - empty-text fallback test
  - max-length truncation test

### Verification (latest)

- Full test suite:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `47 passed`
- Live webhook probe via public URL:
  - `/webhook` returned `200` after server restart (no Telegram send 400/500).

### Continued Implementation (empty LLM output guard)

- Hardened `app/core/orchestrator.py`:
  - if assistant content is empty (or only `<think>...</think>`), returns safe fallback
    `"I can't do that right now."` instead of empty text
  - logs empty-content cases for easier runtime diagnosis
- Added `tests/test_orchestrator.py`:
  - empty-content fallback behavior
  - think-only-content fallback behavior
  - think-strip + visible-content success behavior

### Verification (latest)

- Full test suite:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `50 passed`

### Continued Implementation (Shopify OAuth failure diagnostics)

- Updated `app/webhook_router.py` HTTP error classification:
  - detects Shopify upstream HTTP failures separately from LLM failures
  - parses Shopify OAuth error pages for `Oauth error app_not_installed`
  - returns actionable user-facing message for app installation misconfiguration
- Added webhook regression test in `tests/test_webhook_security.py`:
  - verifies Shopify `app_not_installed` upstream error yields a clear friendly message

### Verification (latest)

- Full test suite:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `51 passed`

### Continued Implementation (Shopify scope diagnostics)

- Improved Shopify GraphQL error surfacing in `app/adapters/commerce/shopify_graphql.py`:
  - maps GraphQL `ACCESS_DENIED` errors to field-aware messages
  - includes scope hints for common cases:
    - `orders` => `read_orders`
    - `products` => `read_products`
- Updated webhook response behavior in `app/webhook_router.py`:
  - for Shopify access-denied errors, returns actionable scope guidance instead of generic retry text
  - logs detailed Shopify error string in structured webhook error event
- Added regression tests:
  - `tests/test_shopify_adapter.py` for access-denied scope hint
  - `tests/test_webhook_security.py` for missing `read_orders` user-facing message

### Verification (latest)

- Full test suite:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `53 passed`

### Continued Implementation (order status scope compatibility)

- Updated `app/adapters/commerce/shopify_queries.py` `ORDER_STATUS_QUERY` to remove
  customer and shipping-address PII fields from the GraphQL selection set.
- This avoids protected-data access restrictions for apps that only have standard
  `read_orders` scope and do not have extra customer-data approvals.

### Verification (latest)

- Runtime probe with current OAuth credentials:
  - `check_order_status('#1001')` now succeeds.
  - `get_daily_sales()` continues to succeed.
- Full test suite:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `53 passed`

### Continued Implementation (Telegram transport switch: webhook + long polling)

- Added shared message execution layer:
  - `app/message_processor.py`
  - centralizes `CONFIRM` handling + orchestrator execution + upstream error mapping
  - reused by both webhook and polling paths
- Added Telegram long polling worker:
  - `app/telegram_polling.py`
  - deletes webhook on polling startup to avoid Telegram webhook/getUpdates conflict
  - consumes `getUpdates`, enforces `ADMIN_CHAT_IDS`, dispatches through shared message processor
- Kept webhook mode fully intact and refactored `app/webhook_router.py` to use shared processor.
- Added `.env`-configurable transport mode in `app/config.py` + `.env.example`:
  - `TELEGRAM_INGRESS_MODE=webhook|polling`
  - `TELEGRAM_POLL_TIMEOUT_SECONDS`
  - `TELEGRAM_POLL_RETRY_DELAY_SECONDS`
  - `TELEGRAM_POLL_DROP_PENDING_UPDATES`
- Updated app lifecycle in `app/application.py`:
  - starts/stops polling background task automatically when `TELEGRAM_INGRESS_MODE=polling`

### Tests Added

- `tests/test_polling_mode.py`
  - verifies polling worker startup in polling mode
  - verifies no polling worker startup in webhook mode

### Verification (latest)

- Full test suite:
  - `uv run pytest tests/ -q --asyncio-mode=auto -s`
  - Result: `55 passed`
