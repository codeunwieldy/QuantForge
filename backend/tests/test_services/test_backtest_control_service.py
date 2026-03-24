"""Tests for backtest cancellation coordination."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.backtest_control_service import BacktestControlService


class FakeAsyncRedis:
    def __init__(self):
        self.values: dict[str, str] = {}

    async def set(self, key: str, value: str, ex: int | None = None):
        self.values[key] = value

    async def get(self, key: str):
        return self.values.get(key)

    async def delete(self, *keys: str):
        for key in keys:
            self.values.pop(key, None)


@pytest.mark.asyncio
async def test_request_cancel_sets_flag_and_revokes_task(monkeypatch):
    service = BacktestControlService()
    fake_redis = FakeAsyncRedis()
    fake_redis.values["backtest_task:bt-1"] = "celery-task-123"
    revoked: list[tuple[str, bool]] = []
    published: list[tuple[str, dict]] = []

    async def fake_get_redis():
        return fake_redis

    async def fake_publish(backtest_id: str, payload: dict):
        published.append((backtest_id, payload))

    async def fake_set_status(backtest_id: str, payload: dict):
        published.append((f"status:{backtest_id}", payload))

    monkeypatch.setattr("app.services.backtest_control_service.get_redis", fake_get_redis)
    monkeypatch.setattr("app.services.backtest_control_service.publish_backtest_progress", fake_publish)
    monkeypatch.setattr("app.services.backtest_control_service.set_backtest_status", fake_set_status)
    monkeypatch.setattr(
        "workers.celery_app.celery_app",
        SimpleNamespace(control=SimpleNamespace(revoke=lambda task_id, terminate=False: revoked.append((task_id, terminate)))),
    )

    result = await service.request_cancel("bt-1")

    assert result == {"task_id": "celery-task-123", "revoked": True}
    assert fake_redis.values["backtest_cancel:bt-1"] == "1"
    assert revoked == [("celery-task-123", False)]
    assert published[0][0] == "bt-1"
    assert "Cancellation requested" in published[0][1]["message"]
