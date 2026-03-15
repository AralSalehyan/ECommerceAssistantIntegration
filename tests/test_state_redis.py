from app.core.state.redis import RedisStateBackend


class FakeRedis:
    def __init__(self):
        self.data = {}

    async def ping(self):
        return True

    async def set(self, key, value, ex=None, nx=False):
        if nx and key in self.data:
            return None
        self.data[key] = value
        return True

    async def get(self, key):
        return self.data.get(key)

    async def delete(self, key):
        self.data.pop(key, None)

    async def exists(self, key):
        return 1 if key in self.data else 0


async def test_redis_backend_interface(monkeypatch):
    fake = FakeRedis()
    backend = RedisStateBackend("redis://localhost:6379")
    backend._redis = fake

    await backend.ensure_connection()
    await backend.set_pending("a", {"k": "v"}, ttl_seconds=10)
    assert (await backend.get_pending("a"))["k"] == "v"
    assert await backend.try_mark_executed("a") is True
    assert await backend.try_mark_executed("a") is False
    assert await backend.is_executed("a") is True
    await backend.unmark_executed("a")
    assert await backend.is_executed("a") is False
    await backend.delete_pending("a")
    assert await backend.get_pending("a") is None
