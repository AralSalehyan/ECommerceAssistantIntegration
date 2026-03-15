# Shopify Ops Copilot — Coding Agent Implementation Plan
**Version:** 7.0 · Portable Core + Pluggable Adapters · Munich Pitch-Safe · GDPR/DSGVO-Consistent  
**Target:** German SME Merchants · Multi-Platform Ready · B2B Internal Tool

---

## 0. North Star

The **Core never imports from adapters.** Adapters import from Core. All platform-specific code lives exclusively in `adapters/`. Swapping Telegram for Slack, or Shopify for Shopware, requires zero changes to `core/`.

```
Telegram ──┐                          ┌── Shopify GraphQL
Slack    ──┤  MessagingAdapter  ──►  Core  ◄──  CommerceAdapter ──┤  Shopware (stub)
Teams    ──┘                          └── WooCommerce (stub)
```

---

## 1. Full Repository Structure

```
shopify-ops-copilot/
├── .env.example
├── requirements.txt
├── pyproject.toml
│
├── app/
│   ├── main.py                         # FastAPI entrypoint — thin, mounts router only
│   ├── config.py                       # Pydantic BaseSettings, singleton `settings`
│   ├── container.py                    # AppContainer — wires all dependencies at startup
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── orchestrator.py             # MiniMax tool loop, <think> stripping, tool dispatch
│   │   ├── tools.py                    # Generic tool functions — call active CommerceAdapter
│   │   ├── tool_registry.py            # Builds LLM tool schema from adapter capabilities
│   │   ├── hitl.py                     # Stage → Confirm → Execute pipeline
│   │   ├── pii.py                      # All masking/redaction — pure functions
│   │   ├── audit.py                    # Audit writer, rotation, retention
│   │   └── state/
│   │       ├── __init__.py
│   │       ├── base.py                 # StateStore Protocol
│   │       ├── memory.py               # In-process dict + TTL
│   │       └── redis.py                # redis.asyncio backend
│   │
│   ├── adapters/
│   │   ├── messaging/
│   │   │   ├── base.py                 # MessagingAdapter Protocol + IncomingMessage dataclass
│   │   │   ├── telegram.py             # Telegram webhook: verify, parse, send
│   │   │   └── slack.py                # Stub — raises NotImplementedError
│   │   │
│   │   ├── commerce/
│   │   │   ├── base.py                 # CommerceAdapter Protocol + all return types
│   │   │   ├── shopify_graphql.py      # Full Shopify implementation
│   │   │   ├── shopify_queries.py      # All GQL query strings (never inline GQL)
│   │   │   ├── shopify_mutations.py    # All GQL mutation strings
│   │   │   └── shopware.py             # Stub — raises NotImplementedError
│   │   │
│   │   └── auth/
│   │       ├── base.py                 # AuthProvider Protocol
│   │       ├── shopify_static_token.py # Reads SHOPIFY_ACCESS_TOKEN from env
│   │       └── shopify_oauth.py        # Stub — raises NotImplementedError
│
└── tests/
    ├── conftest.py                     # Shared fixtures, mock adapters
    ├── test_pii.py
    ├── test_hitl.py
    ├── test_tool_registry.py
    ├── test_state_memory.py
    ├── test_state_redis.py
    ├── test_audit.py
    ├── test_shopify_adapter.py
    └── test_webhook_security.py
```

---

## 2. Environment Variables (`.env.example`)

```dotenv
# --- Backend Selection ---
COMMERCE_BACKEND=shopify          # shopify | shopware | woocommerce
MESSAGING_BACKEND=telegram        # telegram | slack | teams

# --- Shopify (only read in adapters/commerce/shopify_graphql.py) ---
SHOPIFY_STORE_DOMAIN=yourstore.myshopify.com
SHOPIFY_ACCESS_TOKEN=shpat_xxx
SHOPIFY_API_VERSION=2026-01       # Never hardcoded in source

# --- LLM ---
MINIMAX_API_KEY=xxx
MINIMAX_MODEL=MiniMax-M2.1

# --- Telegram (only read in adapters/messaging/telegram.py) ---
TELEGRAM_BOT_TOKEN=xxx
TELEGRAM_SECRET_TOKEN=xxx
ADMIN_CHAT_IDS=111111,222222      # Comma-separated int list

# --- State ---
STATE_BACKEND=memory              # memory | redis
REDIS_URL=redis://localhost:6379  # Required if STATE_BACKEND=redis

# --- Audit ---
AUDIT_LOG_PATH=./audit.log
AUDIT_LOG_MODE=masked             # masked | encrypted
AUDIT_RETENTION_DAYS=30
AUDIT_MAX_MB=10                   # Rotate when file exceeds this size
```

**Rule:** `config.py` loads **all** env vars. Adapter files read only from `settings` — never from `os.environ` directly.

---

## 3. Data Contracts (Shared Types)

Define in `adapters/commerce/base.py` and `adapters/messaging/base.py`. These are the only types that cross the Core <-> Adapter boundary.

### Commerce Types

```python
# adapters/commerce/base.py

from dataclasses import dataclass
from typing import Literal, Set
from enum import Enum

class CapabilityFlag(str, Enum):
    DAILY_SALES    = "daily_sales"
    ORDER_STATUS   = "order_status"
    PRODUCT_SEARCH = "product_search"
    ADDRESS_UPDATE = "address_update"

@dataclass
class SalesReport:
    total_revenue: float
    order_count: int
    currency: str

@dataclass
class OrderStatus:
    order_number: str
    financial_status: str
    fulfillment_status: str
    total_price: float
    currency: str
    created_at: str
    updated_at: str
    # Customer fields: always pre-masked by adapter before returning

@dataclass
class ProductResult:
    product_id: str
    title: str
    price: float
    currency: str
    available: bool

@dataclass
class StagedAction:
    action_id: str
    order_number: str
    masked_address_preview: str
    expires_in_seconds: int = 300

@dataclass
class ExecutionResult:
    success: bool
    error_code: str | None = None
    error_message: str | None = None
    shopify_user_errors: list[dict] | None = None
```

### Messaging Types

```python
# adapters/messaging/base.py

from dataclasses import dataclass

@dataclass
class IncomingMessage:
    chat_id: int
    text: str
    locale_hint: str | None   # e.g. "de" — for future i18n
    raw: dict                  # original payload, never sent to LLM
```

---

## 4. Adapter Protocols (Interfaces)

### `CommerceAdapter` Protocol

```python
# adapters/commerce/base.py

from typing import Protocol, Set

class CommerceAdapter(Protocol):
    capabilities: Set[CapabilityFlag]

    async def get_daily_sales(self) -> SalesReport: ...
    async def check_order_status(self, order_number: str) -> OrderStatus: ...
    async def search_products(self, query: str, max_price: float | None) -> list[ProductResult]: ...
    async def stage_address_update(self, order_number: str, new_address: str) -> StagedAction: ...
    async def execute_address_update(self, action_id: str, order_number: str, new_address: str) -> ExecutionResult: ...
```

**Capability rule:** If `ADDRESS_UPDATE not in adapter.capabilities`, `stage_address_update` must raise `CapabilityNotSupported`. The Tool Registry will not offer this tool to the LLM at all.

### `MessagingAdapter` Protocol

```python
# adapters/messaging/base.py

from typing import Protocol

class MessagingAdapter(Protocol):
    async def verify_request(self, headers: dict, body: bytes) -> bool: ...
    async def parse_update(self, payload: dict) -> IncomingMessage: ...
    async def send_message(self, chat_id: int, text: str) -> None: ...
```

### `AuthProvider` Protocol

```python
# adapters/auth/base.py

from typing import Protocol

class AuthProvider(Protocol):
    async def get_access_token(self) -> str: ...
    async def refresh_if_needed(self) -> None: ...
```

---

## 5. Core Implementation

### 5.1 PII Shield (`core/pii.py`)

Pure functions only — no I/O, no state, fully unit-testable.

```python
def mask_name(name: str) -> str:
    # "John Doe" -> "J*** D***"

def mask_address(address: dict) -> dict:
    # Remove house number and street. Keep city only -> "Munchen (masked)"

def mask_postal_for_audit(postal: str) -> str:
    # "80331" -> "****31"  (last 3 chars retained for audit)

def strip_contact_fields(data: dict) -> dict:
    # Unconditionally remove: email, phone, any key matching PII_FIELD_NAMES

def redact_order_status(raw: dict) -> OrderStatus:
    # Apply all masking rules to a raw Shopify order response.
```

**Invariant:** Every method on `CommerceAdapter` that returns customer-adjacent data **must** apply these functions before returning. The Core never calls PII functions directly on LLM output — only adapters call them on raw API data.

---

### 5.2 State Store (`core/state/`)

#### Protocol (`base.py`)

```python
class StateStore(Protocol):
    async def set_pending(self, action_id: str, payload: dict, ttl_seconds: int = 300) -> None: ...
    async def get_pending(self, action_id: str) -> dict | None: ...
    async def delete_pending(self, action_id: str) -> None: ...
    async def mark_executed(self, action_id: str, ttl_seconds: int = 86400) -> None: ...
    async def is_executed(self, action_id: str) -> bool: ...
```

#### Pending Action Schema

```python
{
    "chat_id": int,
    "type": "ADDRESS_UPDATE",        # extensible for future action types
    "order_number": str,
    "new_address": str,              # raw — stored in state, never re-sent to LLM
    "expires_at": float,             # epoch seconds
    "created_at": float
}
```

#### `MemoryStateBackend` (`memory.py`)

- Plain `dict` for `_pending` and `_executed`.
- TTL enforced lazily on `get_pending`: if `time.time() > expires_at`, treat as not found and delete.
- **Warning:** Single worker only. Document this explicitly with a startup assertion: if `STATE_BACKEND=memory` and worker count > 1, raise `ImproperlyConfigured`.

#### `RedisStateBackend` (`redis.py`)

- `redis.asyncio` client.
- `set_pending`: `SET key value EX ttl_seconds` (native TTL, atomic).
- `mark_executed`: `SET exec:{action_id} 1 EX 86400`.
- `is_executed`: `EXISTS exec:{action_id}`.
- Connection failure at startup: raise immediately, do not fall back to memory silently.

---

### 5.3 HITL Engine (`core/hitl.py`)

Two responsibilities:

**A. Staging (called by LLM tool loop):**

```python
async def stage_action(
    chat_id: int,
    order_number: str,
    new_address: str,
    state: StateStore,
    commerce: CommerceAdapter,
    pii: module
) -> str:
```

1. Generate `action_id = str(uuid4())`.
2. Store `{chat_id, type, order_number, new_address, expires_at, created_at}` in `StateStore` with `ttl=300`.
3. Compute `masked_preview = pii.mask_address({"street": new_address})`.
4. Return instruction string for LLM to relay verbatim:
   ```
   Action staged. Tell the user to reply exactly:
   CONFIRM {action_id}

   Preview: Order {order_number} -> address will update to: {masked_preview}
   Expires in 5 minutes.
   ```
5. `new_address` is **never included** in this return string.

**B. Confirmation (called by webhook, bypasses LLM entirely):**

```python
async def handle_confirm(
    chat_id: int,
    raw_text: str,
    state: StateStore,
    commerce: CommerceAdapter,
    audit: AuditLogger
) -> str:
```

Validation sequence — fail fast, return user-readable string on first failure:

| Check | Failure Message |
|---|---|
| Parse `action_id` from text | `"Invalid confirmation format."` |
| `state.get_pending(action_id)` returns value | `"No pending action found."` |
| `action["chat_id"] == chat_id` | `"This confirmation does not belong to you."` |
| `time.time() < action["expires_at"]` | `"Confirmation expired. Please restart the request."` |
| `not await state.is_executed(action_id)` | `"This action was already executed."` |

On all checks passed:

1. Call `commerce.execute_address_update(action_id, order_number, new_address)`.
2. Parse `ExecutionResult`:
   - `success=True` -> `state.mark_executed()`, write audit `SUCCESS`, return success message.
   - `success=False` -> map `error_code`:
     - `TAX_LINE_RESTRICTION` or `SHIPPING_RESTRICTION` -> `"Shopify blocked this update due to order constraints. Please edit manually in the Shopify admin."`
     - All others -> `"Update failed: {error_message}. Please try again or edit in Shopify admin."`
   - Write audit `FAIL` with `error_code`.

**Rule:** Never guess at errors. Only use `ExecutionResult.error_code` and `ExecutionResult.shopify_user_errors` — never parse error strings.

---

### 5.4 Tool Registry (`core/tool_registry.py`)

Dynamically builds the tool list passed to MiniMax based on the active adapter's declared capabilities.

```python
ALL_TOOL_DEFINITIONS = {
    CapabilityFlag.DAILY_SALES:    { ...openai function schema... },
    CapabilityFlag.ORDER_STATUS:   { ...openai function schema... },
    CapabilityFlag.PRODUCT_SEARCH: { ...openai function schema... },
    CapabilityFlag.ADDRESS_UPDATE: { ...openai function schema... },
}

def build_tool_list(capabilities: Set[CapabilityFlag]) -> list[dict]:
    return [ALL_TOOL_DEFINITIONS[cap] for cap in capabilities if cap in ALL_TOOL_DEFINITIONS]
```

The LLM is never offered a tool the backend cannot fulfill. Capability gaps are invisible to the LLM.

**Full Tool Schemas:**

```python
# get_daily_sales
{
    "type": "function",
    "function": {
        "name": "get_daily_sales",
        "description": "Returns today's total revenue and order count. Contains no PII.",
        "parameters": {"type": "object", "properties": {}, "required": []}
    }
}

# check_order_status
{
    "type": "function",
    "function": {
        "name": "check_order_status",
        "description": "Returns fulfillment and payment status for a given order number.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_number": {"type": "string", "description": "Order number e.g. #1001"}
            },
            "required": ["order_number"]
        }
    }
}

# search_products
{
    "type": "function",
    "function": {
        "name": "search_products",
        "description": "Searches the product catalog. Returns title, price, availability.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_price": {"type": "number", "description": "Optional upper price filter"}
            },
            "required": ["query"]
        }
    }
}

# stage_address_update
{
    "type": "function",
    "function": {
        "name": "stage_address_update",
        "description": "Stages a shipping address change for human confirmation. Never executes directly. Always call this — never make changes yourself.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_number": {"type": "string"},
                "new_address": {"type": "string", "description": "Full new shipping address as provided by the user"}
            },
            "required": ["order_number", "new_address"]
        }
    }
}
```

---

### 5.5 Generic Tool Functions (`core/tools.py`)

These call the active `CommerceAdapter` stored in `AppContainer`. The LLM never knows which backend is active.

```python
async def get_daily_sales() -> dict:
    report = await container.commerce.get_daily_sales()
    return {"total_revenue": report.total_revenue, "order_count": report.order_count, "currency": report.currency}

async def check_order_status(order_number: str) -> dict:
    status = await container.commerce.check_order_status(order_number)
    return dataclasses.asdict(status)   # already masked by adapter

async def search_products(query: str, max_price: float | None = None) -> list[dict]:
    results = await container.commerce.search_products(query, max_price)
    return [dataclasses.asdict(r) for r in results]

async def stage_address_update(chat_id: int, order_number: str, new_address: str) -> str:
    return await hitl.stage_action(chat_id, order_number, new_address, ...)
```

---

### 5.6 LLM Orchestrator (`core/orchestrator.py`)

```python
class LLMOrchestrator:
    def __init__(self, api_key: str, model: str, tool_list: list[dict]): ...

    async def run(self, chat_id: int, user_text: str) -> str:
```

Tool loop:

```
1. Build messages = [system_prompt, {"role": "user", "content": user_text}]
2. POST to MiniMax with tools = tool_list
3. If response has tool_calls:
   a. For each tool_call:
      - Dispatch to core/tools.py by function name
      - Append assistant message (with tool_calls)
      - Append tool result message
   b. Re-invoke LLM with updated messages
   c. Repeat until no tool_calls in response
4. Extract final text content
5. Strip <think>...</think> blocks (regex, non-greedy)
6. Return cleaned text
```

**Think-stripping:**
```python
import re
def strip_think_tags(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
```

**System Prompt** (`core/system_prompt.py`):
```
You are Ops Copilot, an internal assistant for a merchant's operations team.

Capabilities:
- Look up today's sales summary
- Check individual order status
- Search the product catalog
- Stage shipping address changes for human approval

Rules:
1. For data queries: call the appropriate tool and summarize concisely.
2. For address changes: ALWAYS call stage_address_update. Never make changes directly.
   After staging, relay the CONFIRM instruction to the user word-for-word.
3. Never repeat or reference raw PII. If data appears unmasked, do not echo it.
4. Be concise. Respond in the same language the user writes in.
5. If a capability is unavailable, say so plainly. Do not fabricate.
```

---

### 5.7 Audit Logger (`core/audit.py`)

```python
class AuditLogger:
    async def write(
        self,
        action_type: str,
        chat_id: int,
        order_number: str,
        raw_postal: str,      # masked internally before writing
        city: str,
        result: Literal["SUCCESS", "FAIL"],
        reason_code: str = ""
    ) -> None: ...
```

**Log line format:**
```
[2026-02-23T11:22:33Z] AddressUpdate | chat_id=123 | order=#1001 | addr=Munchen ****31 | status=SUCCESS
[2026-02-23T11:23:01Z] AddressUpdate | chat_id=123 | order=#1001 | addr=Munchen ****31 | status=FAIL | code=TAX_LINE_RESTRICTION
```

**Masked address format:** `{city} ****{postal[-3:]}` — no street, no house number, no full postal code.

**Rotation logic:**
- Check on every write: if `datetime.utcnow().date() != last_write_date` -> rotate.
- Check file size: if `os.path.getsize(path) > AUDIT_MAX_MB * 1024 * 1024` -> rotate.
- Rotated filename: `audit.YYYY-MM-DD.log` (append date suffix).
- At startup: scan log directory, delete rotated files older than `AUDIT_RETENTION_DAYS`.

**Encrypted mode (stub):**
```python
if settings.AUDIT_LOG_MODE == "encrypted":
    raise NotImplementedError("Encrypted audit mode requires KMS configuration. See docs/encrypted-audit.md.")
```

---

## 6. Adapter Implementations

### 6.1 Shopify GraphQL Adapter (`adapters/commerce/shopify_graphql.py`)

```python
class ShopifyGraphQLAdapter:
    capabilities = {
        CapabilityFlag.DAILY_SALES,
        CapabilityFlag.ORDER_STATUS,
        CapabilityFlag.PRODUCT_SEARCH,
        CapabilityFlag.ADDRESS_UPDATE,
    }

    def __init__(self, domain: str, auth: AuthProvider, api_version: str):
        self._domain = domain
        self._auth = auth
        self._api_version = api_version   # always from settings, never hardcoded

    async def _query(self, gql: str, variables: dict = {}) -> dict:
        # token = await self._auth.get_access_token()
        # url = f"https://{self._domain}/admin/api/{self._api_version}/graphql.json"
        # httpx.AsyncClient POST, header X-Shopify-Access-Token
        # Raise ShopifyGraphQLError if response["errors"] non-empty

    async def get_daily_sales(self) -> SalesReport:
        # GQL from shopify_queries.py
        # Filter: createdAt >= today 00:00 UTC
        # Aggregate: sum totalPriceSet.shopMoney.amount, count orders
        # Return SalesReport — no customer fields fetched at all

    async def check_order_status(self, order_number: str) -> OrderStatus:
        # GQL from shopify_queries.py — fetch by name field
        # Apply: pii.redact_order_status() before building OrderStatus
        # Return OrderStatus

    async def search_products(self, query: str, max_price: float | None) -> list[ProductResult]:
        # GQL from shopify_queries.py
        # If max_price: add price filter in GQL variables
        # Return [ProductResult] — no customer fields

    async def execute_address_update(self, action_id: str, order_number: str, new_address: str) -> ExecutionResult:
        # GQL mutation from shopify_mutations.py: orderUpdate
        # Parse userErrors:
        #   - Empty -> ExecutionResult(success=True)
        #   - Non-empty -> map to ExecutionResult(success=False, error_code=..., shopify_user_errors=...)
        # Never parse error strings. Use Shopify error codes from userErrors[].code
```

**GQL files rule:** All query strings live in `shopify_queries.py` and `shopify_mutations.py` as module-level string constants. Zero inline GQL anywhere else in the codebase.

---

### 6.2 Telegram Adapter (`adapters/messaging/telegram.py`)

```python
class TelegramAdapter:
    def __init__(self, bot_token: str, secret_token: str, admin_chat_ids: list[int]): ...

    async def verify_request(self, headers: dict, body: bytes) -> bool:
        # Check: headers["X-Telegram-Bot-Api-Secret-Token"] == self._secret_token
        # Return bool — caller raises HTTP 403 on False

    async def parse_update(self, payload: dict) -> IncomingMessage:
        # Extract: chat_id, text, detect locale from language_code if present
        # Return IncomingMessage

    async def send_message(self, chat_id: int, text: str) -> None:
        # POST https://api.telegram.org/bot{token}/sendMessage
        # {chat_id, text, parse_mode: "HTML"} — no Markdown to avoid formatting bugs
```

**Whitelist check lives in `main.py` webhook handler, not inside the adapter:**
```python
msg = await messaging.parse_update(payload)
if msg.chat_id not in settings.admin_chat_ids:
    raise HTTPException(status_code=403)
```
This keeps the adapter reusable for non-whitelisted scenarios in future.

---

### 6.3 Shopify Static Token Auth (`adapters/auth/shopify_static_token.py`)

```python
class ShopifyStaticTokenAuth:
    def __init__(self, token: str): ...
    async def get_access_token(self) -> str: return self._token
    async def refresh_if_needed(self) -> None: pass   # no-op for static token
```

---

### 6.4 Stubs

```python
# adapters/messaging/slack.py
class SlackAdapter:
    async def verify_request(self, headers, body): raise NotImplementedError("Slack adapter not yet implemented")
    ...

# adapters/commerce/shopware.py
class ShopwareAdapter:
    capabilities = {CapabilityFlag.DAILY_SALES, CapabilityFlag.ORDER_STATUS}  # declare now, implement later
    async def get_daily_sales(self): raise NotImplementedError("Shopware adapter not yet implemented")
    ...
```

Stubs **must declare their capability set** even before implementation, so the Tool Registry degrades gracefully.

---

## 7. Dependency Injection (`app/container.py`)

```python
class AppContainer:
    commerce: CommerceAdapter
    messaging: MessagingAdapter
    state: StateStore
    audit: AuditLogger
    orchestrator: LLMOrchestrator

def build_container(settings: Settings) -> AppContainer:
    # Auth
    if settings.commerce_backend == "shopify":
        auth = ShopifyStaticTokenAuth(settings.shopify_access_token)
        commerce = ShopifyGraphQLAdapter(settings.shopify_store_domain, auth, settings.shopify_api_version)
    else:
        raise ImproperlyConfigured(f"Unknown COMMERCE_BACKEND: {settings.commerce_backend}")

    # Messaging
    if settings.messaging_backend == "telegram":
        messaging = TelegramAdapter(settings.telegram_bot_token, settings.telegram_secret_token, settings.admin_chat_ids)
    else:
        raise ImproperlyConfigured(f"Unknown MESSAGING_BACKEND: {settings.messaging_backend}")

    # State
    if settings.state_backend == "memory":
        state = MemoryStateBackend()
    elif settings.state_backend == "redis":
        state = RedisStateBackend(settings.redis_url)
    else:
        raise ImproperlyConfigured(f"Unknown STATE_BACKEND: {settings.state_backend}")

    audit = AuditLogger(settings)
    tool_list = build_tool_list(commerce.capabilities)
    orchestrator = LLMOrchestrator(settings.minimax_api_key, settings.minimax_model, tool_list)

    return AppContainer(commerce=commerce, messaging=messaging, state=state, audit=audit, orchestrator=orchestrator)
```

`AppContainer` is built once at startup, stored on `app.state`, and injected via FastAPI dependency.

---

## 8. Webhook Handler (`app/main.py`)

```python
app = FastAPI()

@app.on_event("startup")
async def startup():
    container = build_container(settings)
    app.state.container = container
    container.audit.purge_old_logs()

@app.post("/webhook")
async def webhook(request: Request):
    c: AppContainer = request.app.state.container
    body = await request.body()

    # Security check 1: platform signature
    if not await c.messaging.verify_request(dict(request.headers), body):
        raise HTTPException(status_code=403, detail="Invalid webhook signature")

    payload = await request.json()
    msg: IncomingMessage = await c.messaging.parse_update(payload)

    # Security check 2: whitelist
    if msg.chat_id not in settings.admin_chat_ids:
        raise HTTPException(status_code=403, detail="Unauthorized chat_id")

    # CONFIRM bypass — never goes to LLM
    if msg.text.upper().startswith("CONFIRM "):
        response = await handle_confirm(msg.chat_id, msg.text, c.state, c.commerce, c.audit)
    else:
        response = await c.orchestrator.run(msg.chat_id, msg.text)

    await c.messaging.send_message(msg.chat_id, response)
    return {"ok": True}
```

---

## 9. Error Handling Reference

| Location | Scenario | Behavior |
|---|---|---|
| Webhook | Invalid signature | HTTP 403, no user message sent |
| Webhook | Non-whitelisted `chat_id` | HTTP 403, no user message sent |
| HITL confirm | `action_id` not found | `"No pending action found."` |
| HITL confirm | Wrong `chat_id` | `"This confirmation does not belong to you."` |
| HITL confirm | Expired | `"Confirmation expired. Please restart."` |
| HITL confirm | Already executed | `"This action was already executed."` |
| Shopify `errors` | GQL-level error | Raise `ShopifyGraphQLError`, surface as `"Shopify API error. Please try again."` |
| Shopify `userErrors` | Tax/shipping block | `"Shopify blocked this update due to order constraints. Please edit manually in the Shopify admin."` |
| Shopify `userErrors` | Other | `"Update failed: {message}. Please try again or edit in Shopify admin."` |
| State | Redis unavailable at startup | `ImproperlyConfigured` — crash loudly, do not fall back silently |
| Adapter | Capability not supported | `CapabilityNotSupported` — Tool Registry prevents LLM from reaching this path |
| LLM | Unknown tool name dispatched | Log warning, return `"I can't do that right now."` |

---

## 10. Security Checklist

- [ ] Webhook signature verified before **any** payload parsing.
- [ ] `ADMIN_CHAT_IDS` whitelist checked before **any** business logic.
- [ ] All PII redacted inside adapters before data crosses into Core.
- [ ] Raw `new_address` stored only in `StateStore` — never re-passes through LLM after staging.
- [ ] Audit log contains: no street, no house number, no email, no phone, no full postal code.
- [ ] `SHOPIFY_API_VERSION` always from `settings` — zero hardcoded strings in source.
- [ ] No `os.environ` calls outside `config.py`.
- [ ] Single worker enforced at runtime when `STATE_BACKEND=memory`.
- [ ] Idempotency: double-execution of `action_id` rejected via `is_executed()` check.
- [ ] Action ownership: `chat_id` match required before execution.
- [ ] Stubs raise `NotImplementedError` — no silent no-ops that appear to succeed.
- [ ] Core has zero imports from `adapters/` — enforced by linter rule or import test.

---

## 11. Testing Plan

| File | Coverage |
|---|---|
| `test_pii.py` | All mask functions: names, addresses, contacts, edge cases (empty, unicode, None) |
| `test_hitl.py` | All 5 CONFIRM validation branches, success path, each `error_code` mapping |
| `test_tool_registry.py` | Capability-filtered tool lists, missing capability excluded, all-capabilities full list |
| `test_state_memory.py` | TTL expiry, set/get/delete, idempotency flag lifecycle |
| `test_state_redis.py` | Same interface as memory, mock `redis.asyncio` |
| `test_audit.py` | Log format, masked postal format, rotation on date change, rotation on size, retention purge |
| `test_shopify_adapter.py` | GQL response parsing, `userErrors` mapping, `SalesReport`/`OrderStatus`/`ProductResult` shapes |
| `test_webhook_security.py` | Invalid signature -> 403, non-whitelisted `chat_id` -> 403, valid -> 200 |

Run: `pytest tests/ -v --asyncio-mode=auto`

---

## 12. Implementation Milestones

### Milestone A — Shopify + Telegram MVP
**Goal:** Working demo. Single backend, single channel.

- [ ] `config.py` with all env vars
- [ ] `adapters/auth/shopify_static_token.py`
- [ ] `adapters/commerce/shopify_graphql.py` — `get_daily_sales`, `check_order_status`, `execute_address_update`
- [ ] `adapters/messaging/telegram.py` — `verify_request`, `parse_update`, `send_message`
- [ ] `core/pii.py` — all masking functions
- [ ] `core/state/memory.py`
- [ ] `core/hitl.py` — `stage_action`, `handle_confirm`
- [ ] `core/tool_registry.py`
- [ ] `core/tools.py`
- [ ] `core/orchestrator.py` — MiniMax tool loop + think stripping
- [ ] `core/audit.py` — masked mode, rotation
- [ ] `app/container.py`, `app/main.py`
- [ ] All Milestone A tests passing

### Milestone B — Proof of Portability
**Goal:** Prove the architecture. Zero changes to `core/`.

Option 1 (messaging): Add `adapters/messaging/slack.py` — full implementation, swap via `MESSAGING_BACKEND=slack`.

Option 2 (commerce): Add `adapters/commerce/shopware.py` — read-only (`DAILY_SALES`, `ORDER_STATUS`). Proves Tool Registry automatically drops `ADDRESS_UPDATE` for this backend.

- [ ] New adapter implemented and tested
- [ ] `container.py` updated with one new `elif` branch
- [ ] Confirm zero diffs in `core/`

### Milestone C — Production Hardening

- [ ] `core/state/redis.py` — full implementation
- [ ] Encrypted audit mode design documented; stub wired to `NotImplementedError`
- [ ] Rate limiting on `/webhook` via `slowapi`
- [ ] Retry + exponential backoff on Shopify GQL calls via `tenacity`
- [ ] Structured error logging with request correlation IDs
- [ ] Multi-worker validation gate: assert single worker when `STATE_BACKEND=memory`
- [ ] Load test HITL flow under concurrency

---

## 13. Dependencies (`requirements.txt`)

```
fastapi
uvicorn[standard]
httpx
pydantic-settings
openai                  # MiniMax uses OpenAI-compat SDK
redis[asyncio]          # Milestone C
tenacity                # Retry/backoff — Milestone C
slowapi                 # Rate limiting — Milestone C
pytest
pytest-asyncio
```

---

## 14. What Is Explicitly Out of Scope (Milestone A)

| Feature | Status |
|---|---|
| Voice message handling | Adapter stub only |
| Encrypted audit logs | `NotImplementedError` stub, design doc in `docs/` |
| Slack / Teams adapters | `NotImplementedError` stubs with capability declarations |
| Shopware / WooCommerce adapters | `NotImplementedError` stubs with capability declarations |
| KMS / secret manager integration | Documented, not implemented |
| Multi-tenant merchant support | Not in scope |
| OAuth auth flow | `NotImplementedError` stub |
| Rate limiting | Milestone C |
| Retry / backoff | Milestone C |
| Product search (Shopify) | Optional — add if Milestone A is ahead of schedule |
