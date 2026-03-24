"""WebSocket routes for real-time backtest progress streaming."""

import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.infrastructure.redis import get_redis

router = APIRouter()


@router.websocket("/ws/backtests/{backtest_id}")
async def backtest_progress_ws(websocket: WebSocket, backtest_id: str):
    """WebSocket endpoint for streaming backtest progress.

    Subscribes to the Redis pub/sub channel for the backtest
    and forwards progress events to the client.
    """
    await websocket.accept()

    channel = f"backtest:{backtest_id}"
    pubsub = None
    try:
        redis = await get_redis()
        pubsub = redis.pubsub()
        await pubsub.subscribe(channel)

        # Also check current status
        status_data = await redis.get(f"backtest_status:{backtest_id}")
        if status_data:
            await websocket.send_text(status_data)

        # Listen for updates
        while True:
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message["type"] == "message":
                data = message["data"]
                if isinstance(data, bytes):
                    data = data.decode("utf-8")
                await websocket.send_text(data)

                # Check if completed or error
                try:
                    parsed = json.loads(data)
                    if parsed.get("type") in ("completed", "cancelled", "error"):
                        break
                except json.JSONDecodeError:
                    pass

            # Small delay to prevent busy loop
            await asyncio.sleep(0.1)

    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await websocket.close()
        except Exception:
            pass
    finally:
        if pubsub is not None:
            try:
                await pubsub.unsubscribe(channel)
            except Exception:
                pass
