import pytest

from app.adapters.commerce.shopware import ShopwareAdapter
from app.core.errors import CapabilityNotSupported


async def test_shopware_daily_sales_parsing(monkeypatch):
    adapter = ShopwareAdapter(
        base_url="https://shopware.example.com",
        access_token="token",
        default_currency="EUR",
    )

    async def fake_post(path, payload):
        assert path == "/api/search/order"
        return {
            "data": [
                {"amountTotal": 12.5, "currency": {"isoCode": "EUR"}},
                {"amountTotal": 7.5, "currency": {"isoCode": "EUR"}},
            ]
        }

    monkeypatch.setattr(adapter, "_post", fake_post)
    report = await adapter.get_daily_sales()
    assert report.total_revenue == 20.0
    assert report.order_count == 2
    assert report.currency == "EUR"


async def test_shopware_order_status_parsing(monkeypatch):
    adapter = ShopwareAdapter(
        base_url="https://shopware.example.com",
        access_token="token",
        default_currency="EUR",
    )

    async def fake_post(path, payload):
        assert path == "/api/search/order"
        assert payload["filter"][0]["field"] == "orderNumber"
        return {
            "data": [
                {
                    "orderNumber": "10001",
                    "amountTotal": 42.5,
                    "currency": {"isoCode": "EUR"},
                    "createdAt": "2026-02-20T10:00:00.000Z",
                    "updatedAt": "2026-02-20T11:00:00.000Z",
                    "transactions": [
                        {"stateMachineState": {"technicalName": "paid", "name": "Paid"}}
                    ],
                    "deliveries": [
                        {"stateMachineState": {"technicalName": "shipped", "name": "Shipped"}}
                    ],
                }
            ]
        }

    monkeypatch.setattr(adapter, "_post", fake_post)
    status = await adapter.check_order_status("10001")
    assert status.order_number == "10001"
    assert status.financial_status == "paid"
    assert status.fulfillment_status == "shipped"
    assert status.total_price == 42.5
    assert status.currency == "EUR"


async def test_shopware_unsupported_capabilities_raise():
    adapter = ShopwareAdapter(
        base_url="https://shopware.example.com",
        access_token="token",
        default_currency="EUR",
    )

    with pytest.raises(CapabilityNotSupported):
        await adapter.search_products("shirt", None)
    with pytest.raises(CapabilityNotSupported):
        await adapter.stage_address_update("10001", "new")
    with pytest.raises(CapabilityNotSupported):
        await adapter.execute_address_update("a", "10001", "new")
