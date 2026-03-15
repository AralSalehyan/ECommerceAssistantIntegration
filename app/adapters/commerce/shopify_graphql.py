from __future__ import annotations

from datetime import UTC, datetime

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from app.adapters.auth.base import AuthProvider
from app.adapters.commerce.base import (
    CapabilityFlag,
    ExecutionResult,
    OrderStatus,
    ProductResult,
    SalesReport,
    StagedAction,
)
from app.adapters.commerce.shopify_mutations import ORDER_UPDATE_MUTATION
from app.adapters.commerce.shopify_queries import (
    DAILY_SALES_QUERY,
    ORDER_ID_BY_NAME_QUERY,
    ORDER_STATUS_QUERY,
    PRODUCT_SEARCH_QUERY,
)
from app.core import pii
from app.core.errors import CapabilityNotSupported, ShopifyGraphQLError


def _is_retryable_exception(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    return False


class ShopifyGraphQLAdapter:
    capabilities = {
        CapabilityFlag.DAILY_SALES,
        CapabilityFlag.ORDER_STATUS,
        CapabilityFlag.PRODUCT_SEARCH,
        CapabilityFlag.ADDRESS_UPDATE,
    }

    def __init__(self, domain: str, auth: AuthProvider, api_version: str):
        self._domain = domain
        self._auth = auth
        self._api_version = api_version

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=8),
        retry=retry_if_exception(_is_retryable_exception),
    )
    async def _post_graphql(self, url: str, payload: dict, headers: dict) -> dict:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()

    async def _query(self, gql: str, variables: dict | None = None) -> dict:
        token = await self._auth.get_access_token()
        url = f"https://{self._domain}/admin/api/{self._api_version}/graphql.json"
        payload = {"query": gql, "variables": variables or {}}
        headers = {
            "Content-Type": "application/json",
            "X-Shopify-Access-Token": token,
        }

        body = await self._post_graphql(url, payload, headers)
        if body.get("errors"):
            raise ShopifyGraphQLError(self._format_graphql_errors(body.get("errors") or []))
        return body.get("data") or {}

    def _format_graphql_errors(self, errors: list[dict]) -> str:
        if not errors:
            return "Shopify GraphQL errors returned"

        first = errors[0]
        code = ((first.get("extensions") or {}).get("code") or "").upper()
        message = str(first.get("message") or "Shopify GraphQL errors returned")
        path = first.get("path") or []
        field = path[0] if path else ""

        if code == "ACCESS_DENIED":
            scope_hint = ""
            if field == "orders":
                scope_hint = " Missing required scope: read_orders."
            elif field == "products":
                scope_hint = " Missing required scope: read_products."
            return f"Shopify GraphQL access denied on '{field}' field.{scope_hint}"

        return f"Shopify GraphQL error: {message}"

    async def get_daily_sales(self) -> SalesReport:
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        query = f"created_at:>={today}"
        data = await self._query(DAILY_SALES_QUERY, {"query": query})
        edges = data.get("orders", {}).get("edges", [])

        total = 0.0
        currency = "USD"
        for edge in edges:
            money = edge.get("node", {}).get("totalPriceSet", {}).get("shopMoney", {})
            amount = money.get("amount")
            if amount is not None:
                total += float(amount)
            if money.get("currencyCode"):
                currency = money["currencyCode"]

        return SalesReport(total_revenue=total, order_count=len(edges), currency=currency)

    async def check_order_status(self, order_number: str) -> OrderStatus:
        query = f"name:{order_number}"
        data = await self._query(ORDER_STATUS_QUERY, {"query": query})
        edges = data.get("orders", {}).get("edges", [])
        if not edges:
            raise ValueError("Order not found")

        raw_order = edges[0].get("node", {})
        masked = pii.redact_order_status(raw_order)
        return OrderStatus(**masked)

    async def search_products(self, query: str, max_price: float | None) -> list[ProductResult]:
        search_query = query
        if max_price is not None:
            search_query = f"{query} variants.price:<=${max_price}"

        data = await self._query(PRODUCT_SEARCH_QUERY, {"query": search_query})
        edges = data.get("products", {}).get("edges", [])

        results: list[ProductResult] = []
        for edge in edges:
            node = edge.get("node", {})
            variant_edges = node.get("variants", {}).get("edges", [])
            first_variant = variant_edges[0]["node"] if variant_edges else {}
            price_raw = first_variant.get("price", 0)
            try:
                price = float(price_raw)
            except (TypeError, ValueError):
                price = 0.0

            available = bool(node.get("availableForSale", False))
            results.append(
                ProductResult(
                    product_id=node.get("id", ""),
                    title=node.get("title", ""),
                    price=price,
                    currency="USD",
                    available=available,
                )
            )

        return results

    async def stage_address_update(self, order_number: str, new_address: str) -> StagedAction:
        if CapabilityFlag.ADDRESS_UPDATE not in self.capabilities:
            raise CapabilityNotSupported("Address update not supported")
        raise NotImplementedError("Address update staging is handled in core.hitl")

    async def execute_address_update(
        self, action_id: str, order_number: str, new_address: str
    ) -> ExecutionResult:
        if CapabilityFlag.ADDRESS_UPDATE not in self.capabilities:
            raise CapabilityNotSupported("Address update not supported")

        order_id = await self._get_order_id(order_number)
        if order_id is None:
            return ExecutionResult(
                success=False,
                error_code="ORDER_NOT_FOUND",
                error_message="Order not found",
            )

        address = self._parse_address(new_address)
        input_data = {
            "id": order_id,
            "shippingAddress": {
                "address1": address["address1"],
                "city": address["city"],
                "zip": address["zip"],
                "countryCode": address["country_code"],
            },
        }
        data = await self._query(ORDER_UPDATE_MUTATION, {"input": input_data})
        payload = data.get("orderUpdate", {})
        user_errors = payload.get("userErrors") or []
        if not user_errors:
            return ExecutionResult(success=True)

        first = user_errors[0]
        return ExecutionResult(
            success=False,
            error_code=first.get("code") or "UNKNOWN_USER_ERROR",
            error_message=first.get("message") or "Unknown Shopify error",
            shopify_user_errors=user_errors,
        )

    async def _get_order_id(self, order_number: str) -> str | None:
        query = f"name:{order_number}"
        data = await self._query(ORDER_ID_BY_NAME_QUERY, {"query": query})
        edges = data.get("orders", {}).get("edges", [])
        if not edges:
            return None
        return edges[0].get("node", {}).get("id")

    def _parse_address(self, value: str) -> dict[str, str]:
        parts = [p.strip() for p in value.split(",") if p.strip()]
        address1 = parts[0] if parts else value.strip()
        city = parts[1] if len(parts) > 1 else "Unknown"
        zip_code = parts[2] if len(parts) > 2 else "00000"
        country = parts[3] if len(parts) > 3 else "DE"
        return {
            "address1": address1,
            "city": city,
            "zip": zip_code,
            "country_code": country,
        }
