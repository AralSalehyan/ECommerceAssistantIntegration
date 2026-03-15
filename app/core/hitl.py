from __future__ import annotations

import asyncio
import time
from uuid import uuid4

from app.core import pii

_action_locks: dict[str, asyncio.Lock] = {}
_action_locks_guard = asyncio.Lock()


async def _get_action_lock(action_id: str) -> asyncio.Lock:
    async with _action_locks_guard:
        lock = _action_locks.get(action_id)
        if lock is None:
            lock = asyncio.Lock()
            _action_locks[action_id] = lock
        return lock


def _parse_confirm(raw_text: str) -> str | None:
    parts = raw_text.strip().split()
    if len(parts) != 2:
        return None
    if parts[0].upper() != "CONFIRM":
        return None
    return parts[1].strip()


async def stage_action(
    chat_id: int,
    order_number: str,
    new_address: str,
    state,
    commerce,
    pii_module=pii,
) -> str:
    action_id = str(uuid4())
    now = time.time()
    pending = {
        "chat_id": chat_id,
        "type": "ADDRESS_UPDATE",
        "order_number": order_number,
        "new_address": new_address,
        "expires_at": now + 300,
        "created_at": now,
    }
    await state.set_pending(action_id, pending, ttl_seconds=300)

    masked_preview = pii_module.mask_address({"street": new_address}).get("city", "(masked)")
    return (
        "Action staged. Tell the user to reply exactly:\n"
        f"CONFIRM {action_id}\n\n"
        f"Preview: Order {order_number} -> address will update to: {masked_preview}\n"
        "Expires in 5 minutes."
    )


async def handle_confirm(
    chat_id: int,
    raw_text: str,
    state,
    commerce,
    audit,
) -> str:
    action_id = _parse_confirm(raw_text)
    if not action_id:
        return "Invalid confirmation format."

    lock = await _get_action_lock(action_id)
    async with lock:
        action = await state.get_pending(action_id)
        if not action:
            return "No pending action found."

        if action.get("chat_id") != chat_id:
            return "This confirmation does not belong to you."

        if time.time() >= float(action.get("expires_at", 0)):
            return "Confirmation expired. Please restart the request."

        if not await state.try_mark_executed(action_id):
            return "This action was already executed."

        try:
            result = await commerce.execute_address_update(
                action_id=action_id,
                order_number=action["order_number"],
                new_address=action["new_address"],
            )
        except Exception:
            await state.unmark_executed(action_id)
            raise

        city, postal = _extract_city_and_postal(action["new_address"])
        if result.success:
            await audit.write(
                action_type="AddressUpdate",
                chat_id=chat_id,
                order_number=action["order_number"],
                raw_postal=postal,
                city=city,
                result="SUCCESS",
                reason_code="",
            )
            return "Address update confirmed and applied successfully."

        error_code = (result.error_code or "").upper()
        await state.unmark_executed(action_id)
        await audit.write(
            action_type="AddressUpdate",
            chat_id=chat_id,
            order_number=action["order_number"],
            raw_postal=postal,
            city=city,
            result="FAIL",
            reason_code=error_code,
        )

        if error_code in {"TAX_LINE_RESTRICTION", "SHIPPING_RESTRICTION"}:
            return (
                "Shopify blocked this update due to order constraints. "
                "Please edit manually in the Shopify admin."
            )

        msg = result.error_message or "Unknown error"
        return f"Update failed: {msg}. Please try again or edit in Shopify admin."


def _extract_city_and_postal(address: str) -> tuple[str, str]:
    parts = [p.strip() for p in address.split(",") if p.strip()]
    city = parts[1] if len(parts) > 1 else "Unknown"
    postal = parts[2] if len(parts) > 2 else "00000"
    return city, postal
