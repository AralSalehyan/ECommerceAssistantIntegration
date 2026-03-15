import time

from app.core.state.memory import MemoryStateBackend


async def test_memory_set_get_delete():
    state = MemoryStateBackend()
    await state.set_pending("a", {"x": 1}, ttl_seconds=10)
    assert (await state.get_pending("a"))["x"] == 1
    await state.delete_pending("a")
    assert await state.get_pending("a") is None


async def test_memory_ttl_expiry():
    state = MemoryStateBackend()
    await state.set_pending("a", {"x": 1, "expires_at": time.time() - 1}, ttl_seconds=1)
    assert await state.get_pending("a") is None


async def test_memory_executed_lifecycle():
    state = MemoryStateBackend()
    assert await state.is_executed("x") is False
    assert await state.try_mark_executed("x", ttl_seconds=10) is True
    assert await state.try_mark_executed("x", ttl_seconds=10) is False
    assert await state.is_executed("x") is True
    await state.unmark_executed("x")
    assert await state.is_executed("x") is False
