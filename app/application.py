from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from contextlib import suppress
import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import settings
from app.container import build_container
from app.core.logging_utils import log_json
from app.webhook_router import build_webhook_router

logger = logging.getLogger("app.webhook")
limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    container = await build_container(settings)
    app.state.container = container
    await container.audit.purge_old_logs()
    polling_task: asyncio.Task | None = None
    stop_event: asyncio.Event | None = None

    if (
        settings.messaging_backend == "telegram"
        and settings.telegram_ingress_mode.lower() == "polling"
    ):
        from app.telegram_polling import run_telegram_polling

        stop_event = asyncio.Event()
        polling_task = asyncio.create_task(run_telegram_polling(container, settings, stop_event))

    yield

    if polling_task:
        assert stop_event is not None
        stop_event.set()
        polling_task.cancel()
        with suppress(asyncio.CancelledError):
            await polling_task


def create_app() -> FastAPI:
    app = FastAPI(lifespan=lifespan)
    app.state.limiter = limiter

    @app.middleware("http")
    async def correlation_id_middleware(request: Request, call_next):
        correlation_id = request.headers.get("X-Request-ID") or request.headers.get("x-request-id")
        if not correlation_id:
            correlation_id = str(uuid4())

        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = correlation_id
        return response

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", "")
        log_json(
            logger,
            logging.WARNING,
            "webhook.rate_limited",
            correlation_id=correlation_id,
            path=str(request.url.path),
            detail=str(exc.detail),
        )
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded."})

    app.include_router(build_webhook_router(limiter))
    return app


app = create_app()
