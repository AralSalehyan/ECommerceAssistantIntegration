from __future__ import annotations

import pytest

from app.adapters.commerce.base import CapabilityFlag, ExecutionResult


class DummyState:
    def __init__(self):
        self.pending = {}
        self.executed = set()

    async def set_pending(self, action_id: str, payload: dict, ttl_seconds: int = 300):
        self.pending[action_id] = payload

    async def get_pending(self, action_id: str):
        return self.pending.get(action_id)

    async def delete_pending(self, action_id: str):
        self.pending.pop(action_id, None)

    async def try_mark_executed(self, action_id: str, ttl_seconds: int = 86400):
        if action_id in self.executed:
            return False
        self.executed.add(action_id)
        return True

    async def mark_executed(self, action_id: str, ttl_seconds: int = 86400):
        self.executed.add(action_id)

    async def unmark_executed(self, action_id: str):
        self.executed.discard(action_id)

    async def is_executed(self, action_id: str):
        return action_id in self.executed


class DummyCommerce:
    capabilities = {
        CapabilityFlag.DAILY_SALES,
        CapabilityFlag.ORDER_STATUS,
        CapabilityFlag.PRODUCT_SEARCH,
        CapabilityFlag.ADDRESS_UPDATE,
    }

    def __init__(self):
        self.next_result = ExecutionResult(success=True)
        self.call_count = 0

    async def execute_address_update(self, action_id: str, order_number: str, new_address: str):
        self.call_count += 1
        return self.next_result


class DummyAudit:
    def __init__(self):
        self.records = []

    async def write(self, **kwargs):
        self.records.append(kwargs)


@pytest.fixture
def dummy_state():
    return DummyState()


@pytest.fixture
def dummy_commerce():
    return DummyCommerce()


@pytest.fixture
def dummy_audit():
    return DummyAudit()
