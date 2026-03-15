from __future__ import annotations

import httpx
import pytest

from app.adapters.messaging.telegram import TelegramAdapter


class _FakeAsyncClient:
    def __init__(self, statuses: list[int], calls: list[dict]):
        self._statuses = statuses
        self._calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url: str, json: dict):
        self._calls.append(json)
        status = self._statuses.pop(0)
        request = httpx.Request("POST", url)
        return httpx.Response(status_code=status, request=request, json={"ok": status < 400})


@pytest.mark.asyncio
async def test_send_message_falls_back_to_plain_text_on_400(monkeypatch):
    statuses = [400, 200]
    calls: list[dict] = []

    def _client_factory(*args, **kwargs):
        return _FakeAsyncClient(statuses, calls)

    monkeypatch.setattr(httpx, "AsyncClient", _client_factory)

    adapter = TelegramAdapter("bot_token", "secret", [1])
    await adapter.send_message(1, "hello <bad>")

    assert len(calls) == 2
    assert calls[0]["parse_mode"] == "HTML"
    assert "parse_mode" not in calls[1]


@pytest.mark.asyncio
async def test_send_message_uses_single_request_when_html_is_valid(monkeypatch):
    statuses = [200]
    calls: list[dict] = []

    def _client_factory(*args, **kwargs):
        return _FakeAsyncClient(statuses, calls)

    monkeypatch.setattr(httpx, "AsyncClient", _client_factory)

    adapter = TelegramAdapter("bot_token", "secret", [1])
    await adapter.send_message(1, "hello")

    assert len(calls) == 1
    assert calls[0]["parse_mode"] == "HTML"


@pytest.mark.asyncio
async def test_send_message_uses_non_empty_fallback_text(monkeypatch):
    statuses = [200]
    calls: list[dict] = []

    def _client_factory(*args, **kwargs):
        return _FakeAsyncClient(statuses, calls)

    monkeypatch.setattr(httpx, "AsyncClient", _client_factory)

    adapter = TelegramAdapter("bot_token", "secret", [1])
    await adapter.send_message(1, "")

    assert len(calls) == 1
    assert calls[0]["text"] == "I couldn't generate a response. Please try again."


@pytest.mark.asyncio
async def test_send_message_truncates_over_telegram_limit(monkeypatch):
    statuses = [200]
    calls: list[dict] = []

    def _client_factory(*args, **kwargs):
        return _FakeAsyncClient(statuses, calls)

    monkeypatch.setattr(httpx, "AsyncClient", _client_factory)

    adapter = TelegramAdapter("bot_token", "secret", [1])
    await adapter.send_message(1, "x" * 5000)

    assert len(calls) == 1
    assert len(calls[0]["text"]) == 4096
    assert calls[0]["text"].endswith("...")
