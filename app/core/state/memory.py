from __future__ import annotations

import asyncio
import time


class MemoryStateBackend:
    def __init__(self):
        self._pending: dict[str, dict] = {}
        self._executed: dict[str, float] = {}
        self._executed_lock = asyncio.Lock()

    async def set_pending(self, action_id: str, payload: dict, ttl_seconds: int = 300) -> None:
        expires_at = time.time() + ttl_seconds
        stored = dict(payload)
        stored["expires_at"] = payload.get("expires_at", expires_at)
        self._pending[action_id] = stored

    async def get_pending(self, action_id: str) -> dict | None:
        item = self._pending.get(action_id)
        if item is None:
            return None
        expires_at = float(item.get("expires_at", 0))
        if expires_at and time.time() > expires_at:
            self._pending.pop(action_id, None)
            return None
        return item

    async def delete_pending(self, action_id: str) -> None:
        self._pending.pop(action_id, None)

    async def try_mark_executed(self, action_id: str, ttl_seconds: int = 86400) -> bool:
        async with self._executed_lock:
            self._prune_executed_locked(action_id)
            if action_id in self._executed:
                return False
            self._executed[action_id] = time.time() + ttl_seconds
            return True

    async def mark_executed(self, action_id: str, ttl_seconds: int = 86400) -> None:
        async with self._executed_lock:
            self._executed[action_id] = time.time() + ttl_seconds

    async def unmark_executed(self, action_id: str) -> None:
        async with self._executed_lock:
            self._executed.pop(action_id, None)

    async def is_executed(self, action_id: str) -> bool:
        async with self._executed_lock:
            self._prune_executed_locked(action_id)
            return action_id in self._executed

    def _prune_executed_locked(self, action_id: str) -> None:
        expires_at = self._executed.get(action_id)
        if expires_at is None:
            return
        if time.time() > expires_at:
            self._executed.pop(action_id, None)
