from __future__ import annotations

from copy import deepcopy

PII_FIELD_NAMES = {
    "email",
    "phone",
    "address1",
    "address2",
    "first_name",
    "last_name",
    "firstname",
    "lastname",
    "street",
}


def mask_name(name: str) -> str:
    if not name:
        return ""
    parts = [p for p in str(name).split() if p]
    masked = []
    for part in parts:
        masked.append(f"{part[0]}***")
    return " ".join(masked)


def mask_address(address: dict) -> dict:
    city = address.get("city") or "(masked)"
    return {"city": f"{city} (masked)"}


def mask_postal_for_audit(postal: str) -> str:
    text = str(postal or "")
    tail = text[-3:] if len(text) >= 3 else text
    return f"****{tail}"


def strip_contact_fields(data: dict) -> dict:
    if not isinstance(data, dict):
        return {}

    sanitized = {}
    for key, value in data.items():
        if str(key).lower() in PII_FIELD_NAMES:
            continue
        if isinstance(value, dict):
            sanitized[key] = strip_contact_fields(value)
        elif isinstance(value, list):
            sanitized[key] = [strip_contact_fields(v) if isinstance(v, dict) else v for v in value]
        else:
            sanitized[key] = value
    return sanitized


def redact_order_status(raw: dict) -> dict:
    payload = deepcopy(raw)
    payload = strip_contact_fields(payload)

    shipping = payload.get("shippingAddress") or {}
    if shipping:
        payload["shippingAddress"] = mask_address(shipping)

    money = payload.get("totalPriceSet", {}).get("shopMoney", {})
    return {
        "order_number": payload.get("name", ""),
        "financial_status": payload.get("displayFinancialStatus", ""),
        "fulfillment_status": payload.get("displayFulfillmentStatus", ""),
        "total_price": float(money.get("amount", 0) or 0),
        "currency": money.get("currencyCode", "USD"),
        "created_at": payload.get("createdAt", ""),
        "updated_at": payload.get("updatedAt", ""),
    }
