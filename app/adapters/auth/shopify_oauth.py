from __future__ import annotations

import asyncio
import time

import httpx

from app.core.errors import ImproperlyConfigured


class ShopifyOAuthAuth:
    def __init__(
        self,
        store_domain: str,
        client_id: str,
        client_secret: str,
        refresh_token: str = "",
        access_token: str = "",
        expires_at_epoch: int = 0,
        token_endpoint: str = "",
    ):
        self._store_domain = store_domain
        self._client_id = client_id
        self._client_secret = client_secret
        self._refresh_token = refresh_token
        self._access_token = access_token
        self._expires_at_epoch = int(expires_at_epoch or 0)
        self._token_endpoint = token_endpoint
        self._lock = asyncio.Lock()

    async def get_access_token(self) -> str:
        await self.refresh_if_needed()
        if not self._access_token:
            raise ImproperlyConfigured("Shopify OAuth access token is not available.")
        return self._access_token

    async def refresh_if_needed(self) -> None:
        async with self._lock:
            if self._access_token and not self._is_expiring():
                return
            await self._refresh_access_token()

    def _is_expiring(self) -> bool:
        if not self._expires_at_epoch:
            return False
        return self._expires_at_epoch <= int(time.time()) + 60

    async def _refresh_access_token(self) -> None:
        endpoint = self._token_endpoint or f"https://{self._store_domain}/admin/oauth/access_token"
        payload = self._build_token_payload()
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                endpoint,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            response.raise_for_status()
            data = response.json()

        token = data.get("access_token")
        if not token:
            raise ImproperlyConfigured("OAuth token endpoint did not return access_token.")
        self._access_token = str(token)

        new_refresh = data.get("refresh_token")
        if new_refresh:
            self._refresh_token = str(new_refresh)

        expires_in = data.get("expires_in")
        if expires_in is None:
            self._expires_at_epoch = 0
        else:
            self._expires_at_epoch = int(time.time()) + int(expires_in)

    def _build_token_payload(self) -> dict[str, str]:
        if not self._client_id or not self._client_secret:
            raise ImproperlyConfigured(
                "Shopify OAuth requires client_id and client_secret."
            )

        if self._refresh_token:
            return {
                "grant_type": "refresh_token",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "refresh_token": self._refresh_token,
            }

        return {
            "grant_type": "client_credentials",
            "client_id": self._client_id,
            "client_secret": self._client_secret,
        }
