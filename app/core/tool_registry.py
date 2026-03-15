from __future__ import annotations

CAP_DAILY_SALES = "daily_sales"
CAP_ORDER_STATUS = "order_status"
CAP_PRODUCT_SEARCH = "product_search"
CAP_ADDRESS_UPDATE = "address_update"

ALL_TOOL_DEFINITIONS = {
    CAP_DAILY_SALES: {
        "type": "function",
        "function": {
            "name": "get_daily_sales",
            "description": "Returns today's total revenue and order count. Contains no PII.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    CAP_ORDER_STATUS: {
        "type": "function",
        "function": {
            "name": "check_order_status",
            "description": "Returns fulfillment and payment status for a given order number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_number": {
                        "type": "string",
                        "description": "Order number e.g. #1001",
                    }
                },
                "required": ["order_number"],
            },
        },
    },
    CAP_PRODUCT_SEARCH: {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": "Searches the product catalog. Returns title, price, availability.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_price": {
                        "type": "number",
                        "description": "Optional upper price filter",
                    },
                },
                "required": ["query"],
            },
        },
    },
    CAP_ADDRESS_UPDATE: {
        "type": "function",
        "function": {
            "name": "stage_address_update",
            "description": (
                "Stages a shipping address change for human confirmation. Never executes directly. "
                "Always call this - never make changes yourself."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "order_number": {"type": "string"},
                    "new_address": {
                        "type": "string",
                        "description": "Full new shipping address as provided by the user",
                    },
                },
                "required": ["order_number", "new_address"],
            },
        },
    },
}


_ORDERED_CAPS = [
    CAP_DAILY_SALES,
    CAP_ORDER_STATUS,
    CAP_PRODUCT_SEARCH,
    CAP_ADDRESS_UPDATE,
]


def _normalize_capability(capability: object) -> str:
    if hasattr(capability, "value"):
        return str(getattr(capability, "value"))
    return str(capability)


def build_tool_list(capabilities: set[object]) -> list[dict]:
    normalized = {_normalize_capability(cap) for cap in capabilities}
    tools: list[dict] = []
    for cap in _ORDERED_CAPS:
        if cap in normalized and cap in ALL_TOOL_DEFINITIONS:
            tools.append(ALL_TOOL_DEFINITIONS[cap])
    return tools
