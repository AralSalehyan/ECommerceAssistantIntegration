from __future__ import annotations

import json

from redis.asyncio import Redis


class RedisStateBackend:
    def __init__(self, redis_url: str):
        self._redis: Redis = Redis.from_url(redis_url, decode_responses=True)

    async def ensure_connection(self) -> None:
        await self._redis.ping()

    async def set_pending(self, action_id: str, payload: dict, ttl_seconds: int = 300) -> None:
        key = f"pending:{action_id}"
        await self._redis.set(key, json.dumps(payload), ex=ttl_seconds)

    async def get_pending(self, action_id: str) -> dict | None:
        key = f"pending:{action_id}"
        value = await self._redis.get(key)
        if value is None:
            return None
        return json.loads(value)

    async def delete_pending(self, action_id: str) -> None:
        await self._redis.delete(f"pending:{action_id}")

    async def try_mark_executed(self, action_id: str, ttl_seconds: int = 86400) -> bool:
        created = await self._redis.set(f"exec:{action_id}", "1", ex=ttl_seconds, nx=True)
        return bool(created)

    async def mark_executed(self, action_id: str, ttl_seconds: int = 86400) -> None:
        await self._redis.set(f"exec:{action_id}", "1", ex=ttl_seconds)

    async def unmark_executed(self, action_id: str) -> None:
        await self._redis.delete(f"exec:{action_id}")

    async def is_executed(self, action_id: str) -> bool:
        exists = await self._redis.exists(f"exec:{action_id}")
        return bool(exists)
