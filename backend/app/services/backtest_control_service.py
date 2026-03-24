"""Redis-backed control helpers for active backtests."""

from __future__ import annotations

import json
from typing import Any

import redis as redis_lib

from app.config import get_settings
from app.infrastructure.redis import get_redis, publish_backtest_progress, set_backtest_status


class BacktestControlService:
    """Coordinate cancel requests and task tracking outside repo-tracked results."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @staticmethod
    def _task_key(backtest_id: str) -> str:
        return f"backtest_task:{backtest_id}"

    @staticmethod
    def _cancel_key(backtest_id: str) -> str:
        return f"backtest_cancel:{backtest_id}"

    def _sync_client(self):
        return redis_lib.from_url(self.settings.redis_url, decode_responses=True)

    def register_task_sync(self, backtest_id: str, task_id: str) -> None:
        client = self._sync_client()
        try:
            client.set(self._task_key(backtest_id), task_id, ex=86_400)
        finally:
            client.close()

    def get_task_id_sync(self, backtest_id: str) -> str | None:
        client = self._sync_client()
        try:
            return client.get(self._task_key(backtest_id))
        finally:
            client.close()

    def is_cancel_requested_sync(self, backtest_id: str) -> bool:
        client = self._sync_client()
        try:
            return client.exists(self._cancel_key(backtest_id)) > 0
        finally:
            client.close()

    def clear_sync(self, backtest_id: str) -> None:
        client = self._sync_client()
        try:
            client.delete(self._task_key(backtest_id), self._cancel_key(backtest_id))
        finally:
            client.close()

    def publish_event_sync(self, backtest_id: str, payload: dict[str, Any]) -> None:
        client = self._sync_client()
        try:
            encoded = json.dumps(payload, default=str)
            client.publish(f"backtest:{backtest_id}", encoded)
            client.set(f"backtest_status:{backtest_id}", encoded, ex=3_600)
        finally:
            client.close()

    async def request_cancel(self, backtest_id: str) -> dict[str, Any]:
        client = await get_redis()
        await client.set(self._cancel_key(backtest_id), "1", ex=86_400)
        task_id = await client.get(self._task_key(backtest_id))
        revoked = False

        if task_id:
            from workers.celery_app import celery_app

            celery_app.control.revoke(task_id, terminate=False)
            revoked = True

        payload = {
            "type": "progress",
            "progress": None,
            "message": "Cancellation requested. Waiting for the worker to stop safely...",
        }
        await publish_backtest_progress(backtest_id, payload)
        await set_backtest_status(backtest_id, payload)
        return {"task_id": task_id, "revoked": revoked}

    async def clear(self, backtest_id: str) -> None:
        client = await get_redis()
        await client.delete(self._task_key(backtest_id), self._cancel_key(backtest_id))
