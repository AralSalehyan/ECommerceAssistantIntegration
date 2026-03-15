from __future__ import annotations

from dataclasses import dataclass

from app.adapters.auth.shopify_oauth import ShopifyOAuthAuth
from app.adapters.auth.shopify_static_token import ShopifyStaticTokenAuth
from app.adapters.commerce.shopify_graphql import ShopifyGraphQLAdapter
from app.adapters.commerce.shopware import ShopwareAdapter
from app.adapters.messaging.slack import SlackAdapter
from app.adapters.messaging.telegram import TelegramAdapter
from app.config import Settings
from app.core.audit import AuditLogger
from app.core.errors import ImproperlyConfigured
from app.core.orchestrator import LLMOrchestrator
from app.core.state.memory import MemoryStateBackend
from app.core.state.redis import RedisStateBackend
from app.core.tool_registry import build_tool_list
from app.core.tools import configure_tools


@dataclass(slots=True)
class AppContainer:
    commerce: object
    messaging: object
    state: object
    audit: AuditLogger
    orchestrator: LLMOrchestrator


async def build_container(settings: Settings) -> AppContainer:
    if settings.commerce_backend == "shopify":
        if settings.shopify_auth_mode == "static":
            auth = ShopifyStaticTokenAuth(settings.shopify_access_token)
        elif settings.shopify_auth_mode == "oauth":
            auth = ShopifyOAuthAuth(
                store_domain=settings.shopify_store_domain,
                client_id=settings.shopify_oauth_client_id,
                client_secret=settings.shopify_oauth_client_secret,
                refresh_token=settings.shopify_oauth_refresh_token,
                access_token=settings.shopify_oauth_access_token,
                expires_at_epoch=settings.shopify_oauth_expires_at_epoch,
                token_endpoint=settings.shopify_oauth_token_endpoint,
            )
        else:
            raise ImproperlyConfigured(f"Unknown SHOPIFY_AUTH_MODE: {settings.shopify_auth_mode}")

        commerce = ShopifyGraphQLAdapter(
            settings.shopify_store_domain,
            auth,
            settings.shopify_api_version,
        )
    elif settings.commerce_backend == "shopware":
        commerce = ShopwareAdapter(
            base_url=settings.shopware_base_url,
            access_token=settings.shopware_access_token,
            default_currency=settings.shopware_default_currency,
        )
    else:
        raise ImproperlyConfigured(f"Unknown COMMERCE_BACKEND: {settings.commerce_backend}")

    if settings.messaging_backend == "telegram":
        messaging = TelegramAdapter(
            settings.telegram_bot_token,
            settings.telegram_secret_token,
            settings.admin_chat_ids,
        )
    elif settings.messaging_backend == "slack":
        messaging = SlackAdapter()
    else:
        raise ImproperlyConfigured(f"Unknown MESSAGING_BACKEND: {settings.messaging_backend}")

    if settings.state_backend == "memory":
        if settings.web_concurrency > 1:
            raise ImproperlyConfigured(
                "STATE_BACKEND=memory supports only single worker. Set WEB_CONCURRENCY=1."
            )
        state = MemoryStateBackend()
    elif settings.state_backend == "redis":
        state = RedisStateBackend(settings.redis_url)
        await state.ensure_connection()
    else:
        raise ImproperlyConfigured(f"Unknown STATE_BACKEND: {settings.state_backend}")

    audit = AuditLogger(settings)
    tool_list = build_tool_list(commerce.capabilities)
    orchestrator = LLMOrchestrator(
        api_key=settings.minimax_api_key,
        model=settings.minimax_model,
        tool_list=tool_list,
        base_url=settings.minimax_base_url,
    )

    container = AppContainer(
        commerce=commerce,
        messaging=messaging,
        state=state,
        audit=audit,
        orchestrator=orchestrator,
    )
    configure_tools(container)
    return container
