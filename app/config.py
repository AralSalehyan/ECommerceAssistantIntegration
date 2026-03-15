from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False)

    commerce_backend: str = Field(default="shopify")
    messaging_backend: str = Field(default="telegram")

    shopify_store_domain: str = ""
    shopify_access_token: str = ""
    shopify_api_version: str = "2026-01"
    shopify_auth_mode: str = "static"
    shopify_oauth_client_id: str = ""
    shopify_oauth_client_secret: str = ""
    shopify_oauth_refresh_token: str = ""
    shopify_oauth_access_token: str = ""
    shopify_oauth_token_endpoint: str = ""
    shopify_oauth_expires_at_epoch: int = 0
    shopware_base_url: str = ""
    shopware_access_token: str = ""
    shopware_default_currency: str = "EUR"

    minimax_api_key: str = ""
    minimax_model: str = "MiniMax-M2.1"
    minimax_base_url: str = "https://api.minimax.io/v1"

    telegram_bot_token: str = ""
    telegram_secret_token: str = ""
    admin_chat_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    webhook_public_url: str = ""
    telegram_ingress_mode: str = "webhook"
    telegram_poll_timeout_seconds: int = 25
    telegram_poll_retry_delay_seconds: float = 1.0
    telegram_poll_drop_pending_updates: bool = False

    state_backend: str = "memory"
    redis_url: str = "redis://localhost:6379"
    web_concurrency: int = 1
    webhook_rate_limit: str = "120/minute"

    audit_log_path: str = "./audit.log"
    audit_log_mode: str = "masked"
    audit_encryption_key: str = ""
    audit_retention_days: int = 30
    audit_max_mb: int = 10

    @field_validator("admin_chat_ids", mode="before")
    @classmethod
    def parse_admin_chat_ids(cls, value: object) -> list[int]:
        if value is None:
            return []
        if isinstance(value, list):
            return [int(v) for v in value]
        if isinstance(value, str):
            items = [i.strip() for i in value.split(",") if i.strip()]
            return [int(v) for v in items]
        raise ValueError("ADMIN_CHAT_IDS must be a comma-separated list or list[int]")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
