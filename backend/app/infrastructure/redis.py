"""Redis connection management."""

from typing import Optional

import redis.asyncio as aioredis

from app.config import get_settings

_redis_client: Optional[aioredis.Redis] = None


async def get_redis() -> aioredis.Redis:
    """Get the Redis client, creating it if necessary."""
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            max_connections=50,
        )
    return _redis_client


async def close_redis() -> None:
    """Close the Redis connection."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.close()
        _redis_client = None


async def publish_backtest_progress(backtest_id: str, data: dict) -> None:
    """Publish backtest progress to a Redis channel."""
    client = await get_redis()
    import json
    await client.publish(f"backtest:{backtest_id}", json.dumps(data))


async def set_backtest_status(backtest_id: str, status: dict) -> None:
    """Set backtest status in Redis for quick polling."""
    client = await get_redis()
    import json
    await client.set(f"backtest_status:{backtest_id}", json.dumps(status), ex=3600)


async def get_backtest_status(backtest_id: str) -> Optional[dict]:
    """Get backtest status from Redis."""
    client = await get_redis()
    import json
    data = await client.get(f"backtest_status:{backtest_id}")
    if data:
        return json.loads(data)
    return None
