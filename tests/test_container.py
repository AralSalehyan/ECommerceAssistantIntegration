from app.config import Settings
from app.container import build_container


async def test_container_shopware_exposes_read_only_tools():
    settings = Settings(
        commerce_backend="shopware",
        shopware_base_url="https://shopware.example.com",
        shopware_access_token="token",
        shopware_default_currency="EUR",
        messaging_backend="telegram",
        telegram_bot_token="tg-token",
        telegram_secret_token="tg-secret",
        admin_chat_ids=[1],
        minimax_api_key="mini-key",
        minimax_model="MiniMax-M2.1",
        minimax_base_url="https://api.minimax.chat/v1",
        state_backend="memory",
        web_concurrency=1,
    )

    container = await build_container(settings)
    tools = container.orchestrator._tool_list
    names = [tool["function"]["name"] for tool in tools]

    assert names == ["get_daily_sales", "check_order_status"]
