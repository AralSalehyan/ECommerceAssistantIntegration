from __future__ import annotations

import logging
import re

import httpx

from app.adapters.messaging.base import IncomingMessage
from app.config import settings
from app.container import AppContainer
from app.core.errors import ShopifyGraphQLError
from app.core.hitl import handle_confirm
from app.core.logging_utils import log_json

logger = logging.getLogger("app.webhook")


async def build_message_response(
    container: AppContainer,
    msg: IncomingMessage,
    correlation_id: str,
    path: str,
) -> str:
    try:
        if msg.text.upper().startswith("CONFIRM "):
            return await handle_confirm(
                msg.chat_id,
                msg.text,
                container.state,
                container.commerce,
                container.audit,
            )
        return await container.orchestrator.run(msg.chat_id, msg.text)
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        url = str(exc.request.url)
        log_json(
            logger,
            logging.ERROR,
            "webhook.llm_http_error",
            correlation_id=correlation_id,
            path=path,
            chat_id=msg.chat_id,
            status_code=status_code,
            url=url,
        )
        if status_code == 401:
            if "minimax" in url:
                return "AI service authentication failed. Please check API credentials and try again."
            return "Upstream authentication failed. Please check configured credentials and try again."
        if "shopify" in url:
            body_excerpt = exc.response.text[:1000] if exc.response is not None else ""
            oauth_error = ""
            match = re.search(r"Oauth error ([a-z_]+)", body_excerpt, flags=re.IGNORECASE)
            if match:
                oauth_error = match.group(1).lower()

            if oauth_error == "app_not_installed":
                return "Shopify app is not installed on this store. Install the app, then try again."
            return "Shopify API authentication failed. Check Shopify OAuth settings and app installation."
        return "AI service is temporarily unavailable. Please try again."
    except ShopifyGraphQLError as exc:
        log_json(
            logger,
            logging.ERROR,
            "webhook.shopify_api_error",
            correlation_id=correlation_id,
            path=path,
            chat_id=msg.chat_id,
            error=str(exc),
        )
        lower = str(exc).lower()
        if "read_orders" in lower:
            return "Shopify app is missing read_orders scope. Update app scopes and reinstall."
        if "read_products" in lower:
            return "Shopify app is missing read_products scope. Update app scopes and reinstall."
        return "Shopify API error. Please try again."
    except Exception as exc:
        log_json(
            logger,
            logging.ERROR,
            "webhook.unhandled_error",
            correlation_id=correlation_id,
            path=path,
            chat_id=msg.chat_id,
            error=str(exc),
        )
        raise
