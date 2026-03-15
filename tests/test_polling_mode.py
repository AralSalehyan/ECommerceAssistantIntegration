from __future__ import annotations

from fastapi.testclient import TestClient
from slowapi import Limiter
from slowapi.util import get_remote_address

from app import application
from app.config import settings


class _FakeAudit:
    async def purge_old_logs(self):
        return None


class _FakeContainer:
    def __init__(self):
        self.audit = _FakeAudit()


def test_polling_mode_starts_background_poller(monkeypatch):
    original_backend = settings.messaging_backend
    original_mode = settings.telegram_ingress_mode
    original_limiter = application.limiter
    settings.messaging_backend = "telegram"
    settings.telegram_ingress_mode = "polling"
    started = {"value": False}

    async def fake_build_container(_settings):
        return _FakeContainer()

    async def fake_run_telegram_polling(container, _settings, stop_event):
        started["value"] = True
        await stop_event.wait()

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    monkeypatch.setattr("app.telegram_polling.run_telegram_polling", fake_run_telegram_polling)

    application.limiter = Limiter(key_func=get_remote_address)
    try:
        test_app = application.create_app()
        with TestClient(test_app):
            pass
        assert started["value"] is True
    finally:
        application.limiter = original_limiter
        settings.messaging_backend = original_backend
        settings.telegram_ingress_mode = original_mode


def test_webhook_mode_does_not_start_background_poller(monkeypatch):
    original_backend = settings.messaging_backend
    original_mode = settings.telegram_ingress_mode
    original_limiter = application.limiter
    settings.messaging_backend = "telegram"
    settings.telegram_ingress_mode = "webhook"
    started = {"value": False}

    async def fake_build_container(_settings):
        return _FakeContainer()

    async def fake_run_telegram_polling(container, _settings, stop_event):
        started["value"] = True
        await stop_event.wait()

    monkeypatch.setattr("app.application.build_container", fake_build_container)
    monkeypatch.setattr("app.telegram_polling.run_telegram_polling", fake_run_telegram_polling)

    application.limiter = Limiter(key_func=get_remote_address)
    try:
        test_app = application.create_app()
        with TestClient(test_app):
            pass
        assert started["value"] is False
    finally:
        application.limiter = original_limiter
        settings.messaging_backend = original_backend
        settings.telegram_ingress_mode = original_mode
