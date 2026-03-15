from app.adapters.commerce.base import CapabilityFlag
from app.core.tool_registry import build_tool_list


def test_tool_registry_filters_capabilities():
    tools = build_tool_list({CapabilityFlag.DAILY_SALES, CapabilityFlag.ORDER_STATUS})
    names = [t["function"]["name"] for t in tools]
    assert names == ["get_daily_sales", "check_order_status"]


def test_tool_registry_all():
    tools = build_tool_list(set(CapabilityFlag))
    names = [t["function"]["name"] for t in tools]
    assert names == [
        "get_daily_sales",
        "check_order_status",
        "search_products",
        "stage_address_update",
    ]
