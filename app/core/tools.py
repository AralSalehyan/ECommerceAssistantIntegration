from __future__ import annotations

import dataclasses

from app.core import hitl

_container = None


def configure_tools(container) -> None:
    global _container
    _container = container


async def get_daily_sales() -> dict:
    report = await _container.commerce.get_daily_sales()
    return {
        "total_revenue": report.total_revenue,
        "order_count": report.order_count,
        "currency": report.currency,
    }


async def check_order_status(order_number: str) -> dict:
    status = await _container.commerce.check_order_status(order_number)
    return dataclasses.asdict(status)


async def search_products(query: str, max_price: float | None = None) -> list[dict]:
    results = await _container.commerce.search_products(query, max_price)
    return [dataclasses.asdict(r) for r in results]


async def stage_address_update(chat_id: int, order_number: str, new_address: str) -> str:
    return await hitl.stage_action(
        chat_id=chat_id,
        order_number=order_number,
        new_address=new_address,
        state=_container.state,
        commerce=_container.commerce,
    )


async def dispatch_tool(name: str, arguments: dict, chat_id: int):
    if name == "get_daily_sales":
        return await get_daily_sales()
    if name == "check_order_status":
        return await check_order_status(order_number=arguments["order_number"])
    if name == "search_products":
        return await search_products(
            query=arguments["query"],
            max_price=arguments.get("max_price"),
        )
    if name == "stage_address_update":
        return await stage_address_update(
            chat_id=chat_id,
            order_number=arguments["order_number"],
            new_address=arguments["new_address"],
        )
    raise KeyError(name)
