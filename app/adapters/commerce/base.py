from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class CapabilityFlag(str, Enum):
    DAILY_SALES = "daily_sales"
    ORDER_STATUS = "order_status"
    PRODUCT_SEARCH = "product_search"
    ADDRESS_UPDATE = "address_update"


@dataclass(slots=True)
class SalesReport:
    total_revenue: float
    order_count: int
    currency: str


@dataclass(slots=True)
class OrderStatus:
    order_number: str
    financial_status: str
    fulfillment_status: str
    total_price: float
    currency: str
    created_at: str
    updated_at: str


@dataclass(slots=True)
class ProductResult:
    product_id: str
    title: str
    price: float
    currency: str
    available: bool


@dataclass(slots=True)
class StagedAction:
    action_id: str
    order_number: str
    masked_address_preview: str
    expires_in_seconds: int = 300


@dataclass(slots=True)
class ExecutionResult:
    success: bool
    error_code: str | None = None
    error_message: str | None = None
    shopify_user_errors: list[dict] | None = None


class CommerceAdapter(Protocol):
    capabilities: set[CapabilityFlag]

    async def get_daily_sales(self) -> SalesReport: ...

    async def check_order_status(self, order_number: str) -> OrderStatus: ...

    async def search_products(self, query: str, max_price: float | None) -> list[ProductResult]: ...

    async def stage_address_update(self, order_number: str, new_address: str) -> StagedAction: ...

    async def execute_address_update(
        self, action_id: str, order_number: str, new_address: str
    ) -> ExecutionResult: ...
