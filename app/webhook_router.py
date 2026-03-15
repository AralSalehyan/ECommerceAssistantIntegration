from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request

from app.adapters.messaging.base import IncomingMessage
from app.config import settings
from app.container import AppContainer
from app.core.logging_utils import log_json
from app.message_processor import build_message_response

logger = logging.getLogger("app.webhook")


def build_webhook_router(limiter) -> APIRouter:
    router = APIRouter()

    @router.post("/webhook")
    @limiter.limit(lambda: settings.webhook_rate_limit)
    async def webhook(request: Request) -> dict[str, bool]:
        c: AppContainer = request.app.state.container
        correlation_id = getattr(request.state, "correlation_id", "")

        body = await request.body()
        if not await c.messaging.verify_request(dict(request.headers), body):
            log_json(
                logger,
                logging.WARNING,
                "webhook.invalid_signature",
                correlation_id=correlation_id,
                path=str(request.url.path),
            )
            raise HTTPException(status_code=403, detail="Invalid webhook signature")

        payload = await request.json()
        msg: IncomingMessage = await c.messaging.parse_update(payload)

        if msg.chat_id not in settings.admin_chat_ids:
            log_json(
                logger,
                logging.WARNING,
                "webhook.unauthorized_chat",
                correlation_id=correlation_id,
                path=str(request.url.path),
                chat_id=msg.chat_id,
            )
            raise HTTPException(status_code=403, detail="Unauthorized chat_id")

        response = await build_message_response(
            container=c,
            msg=msg,
            correlation_id=correlation_id,
            path=str(request.url.path),
        )

        await c.messaging.send_message(msg.chat_id, response)
        log_json(
            logger,
            logging.INFO,
            "webhook.processed",
            correlation_id=correlation_id,
            path=str(request.url.path),
            chat_id=msg.chat_id,
        )
        return {"ok": True}

    return router
