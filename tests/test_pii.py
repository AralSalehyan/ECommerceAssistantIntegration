from app.core import pii


def test_mask_name():
    assert pii.mask_name("John Doe") == "J*** D***"


def test_mask_address_city_only():
    masked = pii.mask_address({"street": "A", "city": "Munchen", "zip": "80331"})
    assert masked == {"city": "Munchen (masked)"}


def test_mask_postal_for_audit():
    assert pii.mask_postal_for_audit("80331") == "****331"


def test_strip_contact_fields_recursive():
    data = {
        "email": "x@example.com",
        "customer": {"phone": "123", "name": "A"},
        "meta": [{"address1": "foo", "keep": "yes"}],
    }
    out = pii.strip_contact_fields(data)
    assert "email" not in out
    assert "phone" not in out["customer"]
    assert "address1" not in out["meta"][0]
    assert out["meta"][0]["keep"] == "yes"


def test_redact_order_status_shape():
    raw = {
        "name": "#1001",
        "displayFinancialStatus": "PAID",
        "displayFulfillmentStatus": "FULFILLED",
        "totalPriceSet": {"shopMoney": {"amount": "10.5", "currencyCode": "EUR"}},
        "createdAt": "2026-01-01T00:00:00Z",
        "updatedAt": "2026-01-01T00:01:00Z",
        "customer": {"email": "x@example.com"},
        "shippingAddress": {"street": "x", "city": "Munchen"},
    }
    status = pii.redact_order_status(raw)
    assert status["order_number"] == "#1001"
    assert status["currency"] == "EUR"
    assert status["total_price"] == 10.5
