import httpx

from app.adapters.auth.shopify_static_token import ShopifyStaticTokenAuth
from app.adapters.commerce.shopify_graphql import ShopifyGraphQLAdapter, _is_retryable_exception
from app.core.errors import ShopifyGraphQLError


async def test_shopify_daily_sales_parsing(monkeypatch):
    adapter = ShopifyGraphQLAdapter("example.myshopify.com", ShopifyStaticTokenAuth("t"), "2026-01")

    async def fake_query(gql, variables=None):
        return {
            "orders": {
                "edges": [
                    {
                        "node": {
                            "totalPriceSet": {
                                "shopMoney": {"amount": "10.0", "currencyCode": "EUR"}
                            }
                        }
                    },
                    {
                        "node": {
                            "totalPriceSet": {
                                "shopMoney": {"amount": "5.5", "currencyCode": "EUR"}
                            }
                        }
                    },
                ]
            }
        }

    monkeypatch.setattr(adapter, "_query", fake_query)
    report = await adapter.get_daily_sales()
    assert report.total_revenue == 15.5
    assert report.order_count == 2
    assert report.currency == "EUR"


async def test_shopify_execute_address_update_user_errors(monkeypatch):
    adapter = ShopifyGraphQLAdapter("example.myshopify.com", ShopifyStaticTokenAuth("t"), "2026-01")

    async def fake_query(gql, variables=None):
        if "OrderIdByName" in gql:
            return {"orders": {"edges": [{"node": {"id": "gid://shopify/Order/1"}}]}}
        return {
            "orderUpdate": {
                "userErrors": [{"code": "TAX_LINE_RESTRICTION", "message": "blocked"}]
            }
        }

    monkeypatch.setattr(adapter, "_query", fake_query)
    result = await adapter.execute_address_update("a", "#1", "x, y, 80331, DE")
    assert result.success is False
    assert result.error_code == "TAX_LINE_RESTRICTION"


def test_retryable_exception_timeout_and_network():
    assert _is_retryable_exception(httpx.ReadTimeout("timeout")) is True
    assert _is_retryable_exception(httpx.NetworkError("network")) is True


def test_retryable_exception_http_status():
    request = httpx.Request("POST", "https://example.com")
    retryable_429 = httpx.HTTPStatusError(
        "rate limited",
        request=request,
        response=httpx.Response(status_code=429, request=request),
    )
    retryable_500 = httpx.HTTPStatusError(
        "server error",
        request=request,
        response=httpx.Response(status_code=500, request=request),
    )
    non_retryable_400 = httpx.HTTPStatusError(
        "bad request",
        request=request,
        response=httpx.Response(status_code=400, request=request),
    )

    assert _is_retryable_exception(retryable_429) is True
    assert _is_retryable_exception(retryable_500) is True
    assert _is_retryable_exception(non_retryable_400) is False


async def test_shopify_query_access_denied_includes_scope_hint(monkeypatch):
    adapter = ShopifyGraphQLAdapter("example.myshopify.com", ShopifyStaticTokenAuth("t"), "2026-01")

    async def fake_post_graphql(url, payload, headers):
        return {
            "errors": [
                {
                    "message": "Access denied for orders field.",
                    "extensions": {"code": "ACCESS_DENIED"},
                    "path": ["orders"],
                }
            ],
            "data": None,
        }

    monkeypatch.setattr(adapter, "_post_graphql", fake_post_graphql)

    try:
        await adapter._query("query { orders(first: 1) { edges { node { id } } } }")
        assert False, "Expected ShopifyGraphQLError"
    except ShopifyGraphQLError as exc:
        assert "read_orders" in str(exc)
