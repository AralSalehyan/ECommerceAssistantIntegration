import asyncio

from app.adapters.commerce.base import ExecutionResult
from app.core.hitl import handle_confirm


async def test_confirm_invalid_format(dummy_state, dummy_commerce, dummy_audit):
    msg = await handle_confirm(1, "CONFIRM", dummy_state, dummy_commerce, dummy_audit)
    assert msg == "Invalid confirmation format."


async def test_confirm_not_found(dummy_state, dummy_commerce, dummy_audit):
    msg = await handle_confirm(1, "CONFIRM x", dummy_state, dummy_commerce, dummy_audit)
    assert msg == "No pending action found."


async def test_confirm_wrong_chat(dummy_state, dummy_commerce, dummy_audit):
    dummy_state.pending["abc"] = {
        "chat_id": 2,
        "order_number": "#1",
        "new_address": "street, city, 80331",
        "expires_at": 9999999999,
    }
    msg = await handle_confirm(1, "CONFIRM abc", dummy_state, dummy_commerce, dummy_audit)
    assert msg == "This confirmation does not belong to you."


async def test_confirm_already_executed(dummy_state, dummy_commerce, dummy_audit):
    dummy_state.pending["abc"] = {
        "chat_id": 1,
        "order_number": "#1",
        "new_address": "street, city, 80331",
        "expires_at": 9999999999,
    }
    dummy_state.executed.add("abc")
    msg = await handle_confirm(1, "CONFIRM abc", dummy_state, dummy_commerce, dummy_audit)
    assert msg == "This action was already executed."


async def test_confirm_success(dummy_state, dummy_commerce, dummy_audit):
    dummy_state.pending["abc"] = {
        "chat_id": 1,
        "order_number": "#1",
        "new_address": "street, city, 80331",
        "expires_at": 9999999999,
    }
    msg = await handle_confirm(1, "CONFIRM abc", dummy_state, dummy_commerce, dummy_audit)
    assert msg == "Address update confirmed and applied successfully."
    assert dummy_audit.records[-1]["result"] == "SUCCESS"


async def test_confirm_second_attempt_is_already_executed(dummy_state, dummy_commerce, dummy_audit):
    dummy_state.pending["abc"] = {
        "chat_id": 1,
        "order_number": "#1",
        "new_address": "street, city, 80331",
        "expires_at": 9999999999,
    }

    first = await handle_confirm(1, "CONFIRM abc", dummy_state, dummy_commerce, dummy_audit)
    second = await handle_confirm(1, "CONFIRM abc", dummy_state, dummy_commerce, dummy_audit)
    assert first == "Address update confirmed and applied successfully."
    assert second == "This action was already executed."
    assert dummy_commerce.call_count == 1


async def test_confirm_concurrent_attempts_execute_once(dummy_state, dummy_audit):
    class SlowCommerce:
        def __init__(self):
            self.call_count = 0

        async def execute_address_update(self, action_id: str, order_number: str, new_address: str):
            self.call_count += 1
            await asyncio.sleep(0.05)
            return ExecutionResult(success=True)

    commerce = SlowCommerce()
    dummy_state.pending["abc"] = {
        "chat_id": 1,
        "order_number": "#1",
        "new_address": "street, city, 80331",
        "expires_at": 9999999999,
    }

    first, second = await asyncio.gather(
        handle_confirm(1, "CONFIRM abc", dummy_state, commerce, dummy_audit),
        handle_confirm(1, "CONFIRM abc", dummy_state, commerce, dummy_audit),
    )
    assert {
        first,
        second,
    } == {
        "Address update confirmed and applied successfully.",
        "This action was already executed.",
    }
    assert commerce.call_count == 1


async def test_confirm_constraint_error(dummy_state, dummy_commerce, dummy_audit):
    dummy_state.pending["abc"] = {
        "chat_id": 1,
        "order_number": "#1",
        "new_address": "street, city, 80331",
        "expires_at": 9999999999,
    }
    dummy_commerce.next_result = ExecutionResult(
        success=False,
        error_code="TAX_LINE_RESTRICTION",
        error_message="blocked",
    )
    msg = await handle_confirm(1, "CONFIRM abc", dummy_state, dummy_commerce, dummy_audit)
    assert "Shopify blocked this update" in msg


async def test_confirm_failure_unmarks_execution_for_retry(dummy_state, dummy_commerce, dummy_audit):
    dummy_state.pending["abc"] = {
        "chat_id": 1,
        "order_number": "#1",
        "new_address": "street, city, 80331",
        "expires_at": 9999999999,
    }
    dummy_commerce.next_result = ExecutionResult(
        success=False,
        error_code="UNKNOWN",
        error_message="temporary failure",
    )

    first = await handle_confirm(1, "CONFIRM abc", dummy_state, dummy_commerce, dummy_audit)
    dummy_commerce.next_result = ExecutionResult(success=True)
    second = await handle_confirm(1, "CONFIRM abc", dummy_state, dummy_commerce, dummy_audit)

    assert "Update failed: temporary failure." in first
    assert second == "Address update confirmed and applied successfully."
