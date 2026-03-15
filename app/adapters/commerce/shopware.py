from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.adapters.commerce.base import (
    CapabilityFlag,
    ExecutionResult,
    OrderStatus,
    ProductResult,
    SalesReport,
    StagedAction,
)
from app.core.errors import CapabilityNotSupported


class ShopwareAdapter:
    capabilities = {CapabilityFlag.DAILY_SALES, CapabilityFlag.ORDER_STATUS}

    def __init__(self, base_url: str, access_token: str, default_currency: str = "EUR"):
        self._base_url = base_url.rstrip("/")
        self._access_token = access_token
        self._default_currency = default_currency

    async def _post(self, path: str, payload: dict) -> dict:
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }
        url = f"{self._base_url}{path}"
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()

    async def get_daily_sales(self) -> SalesReport:
        start = datetime.now(UTC).strftime("%Y-%m-%dT00:00:00.000Z")
        payload = {
            "filter": [
                {
                    "type": "range",
                    "field": "createdAt",
                    "parameters": {"gte": start},
                }
            ],
            "limit": 500,
        }
        data = await self._post("/api/search/order", payload)
        orders = data.get("data") or []

        total = 0.0
        currency = self._default_currency
        for order in orders:
            amount = order.get("amountTotal")
            if amount is not None:
                total += float(amount)
            order_currency = _extract_currency(order)
            if order_currency:
                currency = order_currency

        return SalesReport(total_revenue=total, order_count=len(orders), currency=currency)

    async def check_order_status(self, order_number: str) -> OrderStatus:
        payload = {
            "filter": [{"type": "equals", "field": "orderNumber", "value": order_number}],
            "associations": {
                "transactions": {"associations": {"stateMachineState": {}}},
                "deliveries": {"associations": {"stateMachineState": {}}},
            },
            "limit": 1,
        }
        data = await self._post("/api/search/order", payload)
        orders = data.get("data") or []
        if not orders:
            raise ValueError("Order not found")

        order = orders[0]
        financial_status = _extract_financial_status(order)
        fulfillment_status = _extract_fulfillment_status(order)
        currency = _extract_currency(order) or self._default_currency

        return OrderStatus(
            order_number=str(order.get("orderNumber") or order_number),
            financial_status=financial_status,
            fulfillment_status=fulfillment_status,
            total_price=float(order.get("amountTotal") or 0.0),
            currency=currency,
            created_at=str(order.get("createdAt") or ""),
            updated_at=str(order.get("updatedAt") or ""),
        )

    async def search_products(self, query: str, max_price: float | None) -> list[ProductResult]:
        raise CapabilityNotSupported("Product search not supported for Shopware backend")

    async def stage_address_update(self, order_number: str, new_address: str) -> StagedAction:
        raise CapabilityNotSupported("Address update not supported for Shopware backend")

    async def execute_address_update(
        self, action_id: str, order_number: str, new_address: str
    ) -> ExecutionResult:
        raise CapabilityNotSupported("Address update not supported for Shopware backend")


def _extract_currency(order: dict) -> str | None:
    currency = order.get("currency") or {}
    code = currency.get("isoCode") or currency.get("iso_code")
    if code:
        return str(code)

    price = order.get("price") or {}
    nested = price.get("currency") or {}
    nested_code = nested.get("isoCode") or nested.get("iso_code")
    if nested_code:
        return str(nested_code)
    return None


def _extract_financial_status(order: dict) -> str:
    transactions = order.get("transactions") or []
    if not transactions:
        return "unknown"
    state = (transactions[0].get("stateMachineState") or {})
    return str(state.get("technicalName") or state.get("name") or "unknown")


def _extract_fulfillment_status(order: dict) -> str:
    deliveries = order.get("deliveries") or []
    if not deliveries:
        return "unfulfilled"
    state = (deliveries[0].get("stateMachineState") or {})
    return str(state.get("technicalName") or state.get("name") or "unfulfilled")
