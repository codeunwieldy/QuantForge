"""Tests for explanation service caching behavior."""

from datetime import date, datetime

import polars as pl
import pytest

from app.core.exceptions import StorageError
from app.services.explanation_service import ExplanationService


class FakeStorage:
    def __init__(self, traces_df: pl.DataFrame, cached_payload: dict | None = None):
        self.traces_df = traces_df
        self.cached_payload = cached_payload
        self.writes: list[tuple[str, str, str, dict]] = []

    def read_cached_explanation(self, backtest_id: str, date_str: str, symbol: str) -> dict:
        if self.cached_payload is None:
            raise StorageError("cache miss")
        return self.cached_payload

    def write_cached_explanation(self, backtest_id: str, date_str: str, symbol: str, payload: dict):
        self.cached_payload = payload
        self.writes.append((backtest_id, date_str, symbol, payload))

    def read_results_traces(self, backtest_id: str) -> pl.DataFrame:
        return self.traces_df


class FakeLLMClient:
    def __init__(self, response: str):
        self.response = response
        self.calls = 0
        self.traces: list[dict] = []

    async def explain_decision_trace(self, trace: dict) -> str:
        self.calls += 1
        self.traces.append(trace)
        return self.response


def build_traces_df() -> pl.DataFrame:
    return pl.DataFrame(
        [
            {
                "date": date(2020, 1, 2),
                "timestamp": datetime(2020, 1, 2, 9, 35),
                "symbol": "MSFT",
                "action": "block",
                "bar_open": 160.0,
                "bar_high": 161.0,
                "bar_low": 159.5,
                "bar_close": 160.5,
                "bar_volume": 1_000_000,
                "signal_value": 0.0,
                "gates_passed": 2,
                "gates_failed": 1,
                "gates_json": '[{"gate_name":"warmup_period","passed":false,"reason":"Bar 1/20 insufficient","value":1.0,"threshold":20.0}]',
                "order_json": '{"action":"block","quantity":null,"price":null,"fill_price":null,"slippage":null,"commission":null,"blocked_by":"warmup_period"}',
                "portfolio_state_json": '{"cash":1000000.0,"invested_pct":0.0}',
                "indicators_json": "{}",
                "fill_price": None,
                "fill_quantity": None,
                "slippage": None,
                "commission": None,
                "timestamp_ns": 0,
                "trace_type": "screen",
                "metadata_json": "{}",
            },
            {
                "date": date(2020, 1, 2),
                "timestamp": datetime(2020, 1, 2, 9, 45),
                "symbol": "MSFT",
                "action": "sell",
                "bar_open": 161.2,
                "bar_high": 161.4,
                "bar_low": 160.8,
                "bar_close": 161.0,
                "bar_volume": 900_000,
                "signal_value": None,
                "gates_passed": 1,
                "gates_failed": 0,
                "gates_json": '[{"gate_name":"primary","passed":true,"reason":"Exited via primary"}]',
                "order_json": '{"action":"sell","quantity":42.0,"price":161.0,"fill_price":161.0,"slippage":0.01,"commission":0.2,"blocked_by":null}',
                "portfolio_state_json": '{"cash":1000100.0,"invested_pct":0.0}',
                "indicators_json": "{}",
                "fill_price": 161.0,
                "fill_quantity": 42.0,
                "slippage": 0.01,
                "commission": 0.2,
                "timestamp_ns": 1,
                "trace_type": "exit",
                "metadata_json": '{"reason":"primary"}',
            }
        ]
    )


@pytest.mark.asyncio
async def test_explanation_service_returns_cached_payload_without_llm_call():
    service = object.__new__(ExplanationService)
    cached = {
        "backtest_id": "bt-1",
        "date": "2020-01-02",
        "symbol": "MSFT",
        "explanation": "cached",
        "action": "block",
        "gates_summary": {"warmup_period": False},
        "cache_version": ExplanationService.CACHE_VERSION,
        "cached": False,
    }
    storage = FakeStorage(build_traces_df(), cached_payload=cached)
    llm_client = FakeLLMClient("fresh")
    service.storage = storage
    service.llm_client = llm_client

    result = await service.explain_trace("bt-1", "2020-01-02", "MSFT")

    assert result["explanation"] == "cached"
    assert result["cached"] is True
    assert llm_client.calls == 0
    assert storage.writes == []


@pytest.mark.asyncio
async def test_explanation_service_caches_generated_payload():
    service = object.__new__(ExplanationService)
    storage = FakeStorage(build_traces_df())
    llm_client = FakeLLMClient("## Decision\nGenerated explanation")
    service.storage = storage
    service.llm_client = llm_client

    result = await service.explain_trace("bt-2", "2020-01-02", "MSFT")

    assert result["cached"] is False
    assert result["action"] == "block"
    assert result["gates_summary"] == {"warmup_period": False}
    assert result["cache_version"] == ExplanationService.CACHE_VERSION
    assert llm_client.calls == 1
    assert len(storage.writes) == 1
    assert storage.cached_payload["explanation"] == "## Decision\nGenerated explanation"


@pytest.mark.asyncio
async def test_explanation_service_uses_clicked_trace_identity_for_sell_rows():
    service = object.__new__(ExplanationService)
    storage = FakeStorage(build_traces_df())
    llm_client = FakeLLMClient("## Decision\nGenerated exit explanation")
    service.storage = storage
    service.llm_client = llm_client

    result = await service.explain_trace(
        "bt-3",
        "2020-01-02",
        "MSFT",
        timestamp="2020-01-02 09:45:00",
        trace_type="exit",
        action="sell",
    )

    assert result["action"] == "sell"
    assert result["trace_type"] == "exit"
    assert result["timestamp"] == "2020-01-02T09:45:00"
    assert llm_client.calls == 1
    assert llm_client.traces[0]["trace_type"] == "exit"
    assert llm_client.traces[0]["action"] == "sell"
    assert storage.writes[0][1] == "2020-01-02__2020-01-02 09:45:00__exit__sell"
