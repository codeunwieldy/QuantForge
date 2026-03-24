"""Unit tests for backtest route helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.api.routes import backtests as backtest_routes


def test_enqueue_backtest_registers_task_id(monkeypatch):
    registered: list[tuple[str, str]] = []

    monkeypatch.setattr(
        "workers.tasks.run_backtest_task",
        SimpleNamespace(delay=lambda *args: SimpleNamespace(id="task-123")),
    )
    monkeypatch.setattr(
        backtest_routes.backtest_control_service,
        "register_task_sync",
        lambda backtest_id, task_id: registered.append((backtest_id, task_id)),
    )

    task_id = backtest_routes._enqueue_backtest(
        "bt-1",
        {"start_date": "2025-01-01", "end_date": "2025-01-31"},
        "class Example: pass",
        "python",
        "event_driven",
    )

    assert task_id == "task-123"
    assert registered == [("bt-1", "task-123")]


@pytest.mark.asyncio
async def test_reconcile_orphaned_cancellation_marks_backtest_cancelled(monkeypatch):
    published: list[tuple[str, dict]] = []
    cleared: list[str] = []
    backtest = SimpleNamespace(
        id="bt-orphan",
        status="cancelling",
        error_message="Cancellation requested.",
        completed_at=None,
    )

    monkeypatch.setattr(backtest_routes.backtest_control_service, "get_task_id_sync", lambda _: None)
    monkeypatch.setattr(
        backtest_routes.backtest_control_service,
        "publish_event_sync",
        lambda backtest_id, payload: published.append((backtest_id, payload)),
    )

    async def fake_clear(backtest_id: str):
        cleared.append(backtest_id)

    monkeypatch.setattr(backtest_routes.backtest_control_service, "clear", fake_clear)

    changed = await backtest_routes._reconcile_orphaned_backtest(backtest)

    assert changed is True
    assert backtest.status == "cancelled"
    assert backtest.error_message == "Backtest cancelled by user."
    assert isinstance(backtest.completed_at, datetime)
    assert backtest.completed_at.tzinfo == timezone.utc
    assert published == [("bt-orphan", {"type": "cancelled", "message": "Backtest cancelled by user."})]
    assert cleared == ["bt-orphan"]


@pytest.mark.asyncio
async def test_reconcile_orphaned_running_marks_backtest_failed(monkeypatch):
    published: list[tuple[str, dict]] = []
    cleared: list[str] = []
    backtest = SimpleNamespace(
        id="bt-running",
        status="running",
        error_message=None,
        completed_at=None,
    )

    monkeypatch.setattr(backtest_routes.backtest_control_service, "get_task_id_sync", lambda _: None)
    monkeypatch.setattr(
        backtest_routes.backtest_control_service,
        "publish_event_sync",
        lambda backtest_id, payload: published.append((backtest_id, payload)),
    )

    async def fake_clear(backtest_id: str):
        cleared.append(backtest_id)

    monkeypatch.setattr(backtest_routes.backtest_control_service, "clear", fake_clear)

    changed = await backtest_routes._reconcile_orphaned_backtest(backtest)

    assert changed is True
    assert backtest.status == "failed"
    assert backtest.error_message == "Backtest worker stopped unexpectedly before the run finished."
    assert published == [("bt-running", {"type": "error", "message": "Backtest worker stopped unexpectedly before the run finished."})]
    assert cleared == ["bt-running"]
