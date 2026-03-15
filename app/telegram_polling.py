from __future__ import annotations

import asyncio
import logging
from uuid import uuid4

import httpx

from app.config import Settings
from app.container import AppContainer
from app.core.logging_utils import log_json
from app.message_processor import build_message_response

logger = logging.getLogger("app.webhook")


async def run_telegram_polling(
    container: AppContainer,
    settings: Settings,
    stop_event: asyncio.Event,
) -> None:
    api_base = f"https://api.telegram.org/bot{settings.telegram_bot_token}"
    offset = 0
    request_timeout = max(5, settings.telegram_poll_timeout_seconds + 10)

    async with httpx.AsyncClient(timeout=request_timeout) as client:
        await _delete_webhook(client, api_base, settings.telegram_poll_drop_pending_updates)

        while not stop_event.is_set():
            try:
                response = await client.get(
                    f"{api_base}/getUpdates",
                    params={
                        "timeout": settings.telegram_poll_timeout_seconds,
                        "offset": offset,
                        "allowed_updates": '["message","edited_message"]',
                    },
                )
                response.raise_for_status()
                payload = response.json()
                if not payload.get("ok"):
                    log_json(
                        logger,
                        logging.WARNING,
                        "polling.get_updates_not_ok",
                        detail=payload,
                    )
                    await asyncio.sleep(settings.telegram_poll_retry_delay_seconds)
                    continue

                updates = payload.get("result") or []
                for update in updates:
                    update_id = int(update.get("update_id", 0))
                    offset = max(offset, update_id + 1)
                    await _process_update(container, settings, update)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log_json(
                    logger,
                    logging.ERROR,
                    "polling.loop_error",
                    error=str(exc),
                )
                await asyncio.sleep(settings.telegram_poll_retry_delay_seconds)


async def _delete_webhook(client: httpx.AsyncClient, api_base: str, drop_pending: bool) -> None:
    response = await client.post(
        f"{api_base}/deleteWebhook",
        params={"drop_pending_updates": str(drop_pending).lower()},
    )
    response.raise_for_status()


async def _process_update(container: AppContainer, settings: Settings, update: dict) -> None:
    msg = await container.messaging.parse_update(update)
    if not msg.chat_id or not msg.text:
        return
    if msg.chat_id not in settings.admin_chat_ids:
        log_json(
            logger,
            logging.WARNING,
            "polling.unauthorized_chat",
            path="/polling",
            chat_id=msg.chat_id,
        )
        return

    correlation_id = str(uuid4())
    response = await build_message_response(
        container=container,
        msg=msg,
        correlation_id=correlation_id,
        path="/polling",
    )
    await container.messaging.send_message(msg.chat_id, response)
    log_json(
        logger,
        logging.INFO,
        "polling.processed",
        correlation_id=correlation_id,
        path="/polling",
        chat_id=msg.chat_id,
    )
