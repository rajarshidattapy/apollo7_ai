import json
from uuid import UUID

import redis.asyncio as redis

from app.config import settings


class IdempotencyStore:
    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._client: redis.Redis | None = None

    async def _get_client(self) -> redis.Redis:
        if self._client is None:
            self._client = redis.from_url(self._redis_url, decode_responses=True)
        return self._client

    async def get(self, key: str) -> dict | None:
        client = await self._get_client()
        raw = await client.get(f"idempotency:{key}")
        if raw is None:
            return None
        return json.loads(raw)

    async def set(self, key: str, value: dict, ttl_seconds: int = 86400) -> None:
        client = await self._get_client()
        await client.set(f"idempotency:{key}", json.dumps(value), ex=ttl_seconds)


def build_idempotency_key(project_id: UUID, operation: str, suffix: str = "") -> str:
    base = f"{project_id}:{operation}"
    return f"{base}:{suffix}" if suffix else base


idempotency_store = IdempotencyStore(settings.redis_url)
