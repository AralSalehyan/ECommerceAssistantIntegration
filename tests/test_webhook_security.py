import httpx
from fastapi.testclient import TestClient

from app.main import app, limiter
from app.core.errors import ShopifyGraphQLError


class FakeMessaging:
    def __init__(self):
        self.last_chat_id = None
        self.last_text = None

    async def verify_request(self, headers, body):
        return (
            headers.get("X-Telegram-Bot-Api-Secret-Token")
            or headers.get("x-telegram-bot-api-secret-token")
        ) == "ok"

    async def parse_update(self, payload):
        from app.adapters.messaging.base import IncomingMessage

        return IncomingMessage(chat_id=1, text="hi", locale_hint="de", raw=payload)

    async def send_message(self, chat_id, text):
        self.last_chat_id = chat_id
        self.last_text = text
        return None


class FakeOrchestrator:
    async def run(self, chat_id, text):
        return "hello"


class FailingOrchestrator:
    async def run(self, chat_id, text):
        request = httpx.Request("POST", "https://api.minimax.chat/v1/chat/completions")
        response = httpx.Response(status_code=401, request=request)
        raise httpx.HTTPStatusError("unauthorized", request=request, response=response)


class FailingShopifyOrchestrator:
    async def run(self, chat_id, text):
        request = httpx.Request("POST", "https://kerimiagent.myshopify.com/admin/oauth/access_token")
        response = httpx.Response(
            status_code=400,
            request=request,
            text="<!DOCTYPE html><title>400 - Oauth error app_not_installed</title>",
        )
        raise httpx.HTTPStatusError("bad_request", request=request, response=response)


class FailingShopifyScopeOrchestrator:
    async def run(self, chat_id, text):
        raise ShopifyGraphQLError(
            "Shopify GraphQL access denied on 'orders' field. Missing required scope: read_orders."
        )


class FakeContainer:
    def __init__(self, orchestrator=None):
        self.messaging = FakeMessaging()
        self.orchestrator = orchestrator or FakeOrchestrator()
        self.state = None
        self.commerce = None
        self.audit = self

    async def purge_old_logs(self):
        return None


def test_webhook_invalid_signature(monkeypatch):
    async def fake_build_container(_settings):
        return FakeContainer()

    monkeypatch.setattr("app.application.build_container", fake_build_container)

    with TestClient(app) as client:
        res = client.post("/webhook", json={"message": {"chat": {"id": 1}, "text": "x"}})
    assert res.status_code == 403


def test_webhook_unauthorized_chat(monkeypatch):
    from app.config import settings

    settings.admin_chat_ids = [2]
    
    async def fake_build_container(_settings):
        return FakeContainer()

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    with TestClient(app) as client:
        res = client.post(
            "/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok"},
            json={"message": {"chat": {"id": 1}, "text": "x"}},
        )
    assert res.status_code == 403


def test_webhook_ok(monkeypatch):
    from app.config import settings

    settings.admin_chat_ids = [1]
    
    async def fake_build_container(_settings):
        return FakeContainer()

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    with TestClient(app) as client:
        res = client.post(
            "/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok"},
            json={"message": {"chat": {"id": 1}, "text": "x"}},
        )
    assert res.status_code == 200
    assert res.json() == {"ok": True}


def test_webhook_sets_correlation_id_header(monkeypatch):
    from app.config import settings

    settings.admin_chat_ids = [1]

    async def fake_build_container(_settings):
        return FakeContainer()

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    with TestClient(app) as client:
        res = client.post(
            "/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok"},
            json={"message": {"chat": {"id": 1}, "text": "x"}},
        )
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID")


def test_webhook_preserves_client_correlation_id(monkeypatch):
    from app.config import settings

    settings.admin_chat_ids = [1]

    async def fake_build_container(_settings):
        return FakeContainer()

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    with TestClient(app) as client:
        res = client.post(
            "/webhook",
            headers={
                "X-Telegram-Bot-Api-Secret-Token": "ok",
                "X-Request-ID": "cid-123",
            },
            json={"message": {"chat": {"id": 1}, "text": "x"}},
        )
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID") == "cid-123"


def test_webhook_rate_limit(monkeypatch):
    from app.config import settings

    original_limit = settings.webhook_rate_limit
    settings.admin_chat_ids = [1]
    settings.webhook_rate_limit = "1/minute"
    limiter._storage.reset()

    async def fake_build_container(_settings):
        return FakeContainer()

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    try:
        with TestClient(app, client=("rate-limit-test", 50000)) as client:
            first = client.post(
                "/webhook",
                headers={"X-Telegram-Bot-Api-Secret-Token": "ok"},
                json={"message": {"chat": {"id": 1}, "text": "x"}},
            )
            second = client.post(
                "/webhook",
                headers={"X-Telegram-Bot-Api-Secret-Token": "ok"},
                json={"message": {"chat": {"id": 1}, "text": "x"}},
            )

        assert first.status_code == 200
        assert second.status_code == 429
        assert second.json()["detail"] == "Rate limit exceeded."
        assert second.headers.get("X-Request-ID")
    finally:
        settings.webhook_rate_limit = original_limit
        limiter._storage.reset()


def test_webhook_llm_401_sends_friendly_message(monkeypatch):
    from app.config import settings

    settings.admin_chat_ids = [1]
    container = FakeContainer(orchestrator=FailingOrchestrator())

    async def fake_build_container(_settings):
        return container

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    with TestClient(app) as client:
        res = client.post(
            "/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok"},
            json={"message": {"chat": {"id": 1}, "text": "x"}},
        )
    assert res.status_code == 200
    assert container.messaging.last_chat_id == 1
    assert "authentication failed" in container.messaging.last_text.lower()


def test_webhook_shopify_oauth_app_not_installed_message(monkeypatch):
    from app.config import settings

    settings.admin_chat_ids = [1]
    container = FakeContainer(orchestrator=FailingShopifyOrchestrator())

    async def fake_build_container(_settings):
        return container

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    with TestClient(app) as client:
        res = client.post(
            "/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok"},
            json={"message": {"chat": {"id": 1}, "text": "x"}},
        )
    assert res.status_code == 200
    assert container.messaging.last_chat_id == 1
    assert "not installed" in container.messaging.last_text.lower()


def test_webhook_shopify_scope_missing_message(monkeypatch):
    from app.config import settings

    settings.admin_chat_ids = [1]
    container = FakeContainer(orchestrator=FailingShopifyScopeOrchestrator())

    async def fake_build_container(_settings):
        return container

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    with TestClient(app) as client:
        res = client.post(
            "/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "ok"},
            json={"message": {"chat": {"id": 1}, "text": "x"}},
        )
    assert res.status_code == 200
    assert container.messaging.last_chat_id == 1
    assert "read_orders" in container.messaging.last_text.lower()
