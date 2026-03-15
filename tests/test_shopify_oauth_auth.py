import time

import pytest

from app.adapters.auth.shopify_oauth import ShopifyOAuthAuth
from app.core.errors import ImproperlyConfigured


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("http error")

    def json(self):
        return self._payload


class _FakeAsyncClient:
    def __init__(self, response: _FakeResponse):
        self._response = response
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, url, data=None, headers=None):
        self.calls.append((url, data, headers))
        return self._response


async def test_oauth_uses_existing_valid_token():
    auth = ShopifyOAuthAuth(
        store_domain="store.myshopify.com",
        client_id="id",
        client_secret="secret",
        refresh_token="refresh",
        access_token="existing",
        expires_at_epoch=int(time.time()) + 3600,
    )
    token = await auth.get_access_token()
    assert token == "existing"


async def test_oauth_refreshes_expired_token(monkeypatch):
    fake_response = _FakeResponse({"access_token": "new-token", "expires_in": 600})
    fake_client = _FakeAsyncClient(fake_response)

    def _factory(*args, **kwargs):
        return fake_client

    monkeypatch.setattr("app.adapters.auth.shopify_oauth.httpx.AsyncClient", _factory)
    auth = ShopifyOAuthAuth(
        store_domain="store.myshopify.com",
        client_id="id",
        client_secret="secret",
        refresh_token="refresh",
        access_token="expired-token",
        expires_at_epoch=int(time.time()) - 10,
    )

    token = await auth.get_access_token()
    assert token == "new-token"
    assert len(fake_client.calls) == 1
    url, payload, headers = fake_client.calls[0]
    assert url.endswith("/admin/oauth/access_token")
    assert payload["grant_type"] == "refresh_token"
    assert headers["Content-Type"] == "application/x-www-form-urlencoded"


async def test_oauth_client_credentials_bootstrap(monkeypatch):
    fake_response = _FakeResponse({"access_token": "cc-token", "expires_in": 600})
    fake_client = _FakeAsyncClient(fake_response)

    def _factory(*args, **kwargs):
        return fake_client

    monkeypatch.setattr("app.adapters.auth.shopify_oauth.httpx.AsyncClient", _factory)
    auth = ShopifyOAuthAuth(
        store_domain="store.myshopify.com",
        client_id="id",
        client_secret="secret",
        refresh_token="",
        access_token="",
        expires_at_epoch=0,
    )

    token = await auth.get_access_token()
    assert token == "cc-token"
    assert len(fake_client.calls) == 1
    _, payload, _ = fake_client.calls[0]
    assert payload["grant_type"] == "client_credentials"


async def test_oauth_refresh_requires_credentials():
    auth = ShopifyOAuthAuth(
        store_domain="store.myshopify.com",
        client_id="",
        client_secret="",
        refresh_token="",
        access_token="",
        expires_at_epoch=0,
    )
    with pytest.raises(ImproperlyConfigured):
        await auth.get_access_token()
