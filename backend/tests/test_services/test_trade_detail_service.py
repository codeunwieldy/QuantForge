"""Tests for trade drilldown payload construction."""

from __future__ import annotations

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import polars as pl

from app.services.trade_detail_service import TradeDetailService
from engine.types import BacktestConfig

ET = ZoneInfo("America/New_York")


def _trade_frame() -> pl.DataFrame:
    return pl.DataFrame(
        [
            {
                "symbol": "APP",
                "entry_date": date(2026, 3, 23),
                "exit_date": date(2026, 3, 23),
                "entry_timestamp": datetime(2026, 3, 23, 9, 40),
                "exit_timestamp": datetime(2026, 3, 23, 9, 50),
                "action": "long",
                "quantity": 50.0,
                "entry_price": 462.77,
                "exit_price": 466.0,
                "pnl": 161.5,
                "pnl_pct": 0.00698,
                "hold_period": 0,
                "hold_minutes": 10,
                "slippage": 0.12,
                "commission": 1.0,
                "exit_reason": "primary",
                "metadata": json.dumps(
                    {
                        "plan": {
                            "entry_time": "09:40",
                            "session_close_time": "10:30",
                            "close_above_yesterday_high": True,
                        },
                        "stop_price": 459.54,
                        "targets": [{"label": "primary", "price": 466.0, "quantity_pct": 1.0}],
                        "exit_fills": [
                            {
                                "timestamp": "2026-03-23T09:50:00",
                                "price": 466.0,
                                "quantity": 50.0,
                                "exit_reason": "primary",
                            }
                        ],
                    }
                ),
            }
        ]
    )


def _trace_frame() -> pl.DataFrame:
    return pl.DataFrame(
        [
            {
                "backtest_id": "bt-opening",
                "date": date(2026, 3, 23),
                "timestamp": datetime(2026, 3, 23, 9, 35),
                "symbol": "APP",
                "bar_open": 463.0,
                "bar_high": 465.0,
                "bar_low": 462.6,
                "bar_close": 464.8,
                "bar_volume": 100000,
                "action": "buy",
                "signal_value": None,
                "gates_passed": 7,
                "gates_failed": 0,
                "gates_json": json.dumps(
                    [
                        {"gate_name": "ema_200_filter", "passed": True, "reason": "Above EMA 200"},
                        {"gate_name": "bullish_fvg", "passed": True, "reason": "FVG confirmed"},
                    ]
                ),
                "order_json": json.dumps({"action": "buy"}),
                "portfolio_state_json": json.dumps({}),
                "indicators_json": json.dumps({"ema_200": 455.4}),
                "fill_price": None,
                "fill_quantity": None,
                "slippage": None,
                "commission": None,
                "timestamp_ns": 1,
                "trace_type": "screen",
                "metadata_json": json.dumps({"reason": "qualified"}),
            },
            {
                "backtest_id": "bt-opening",
                "date": date(2026, 3, 23),
                "timestamp": datetime(2026, 3, 23, 9, 40),
                "symbol": "APP",
                "bar_open": 462.77,
                "bar_high": 463.1,
                "bar_low": 462.4,
                "bar_close": 462.9,
                "bar_volume": 120000,
                "action": "buy",
                "signal_value": None,
                "gates_passed": 1,
                "gates_failed": 0,
                "gates_json": json.dumps([{"gate_name": "entry_window", "passed": True, "reason": "Entered"}]),
                "order_json": json.dumps({"action": "buy"}),
                "portfolio_state_json": json.dumps({}),
                "indicators_json": json.dumps({}),
                "fill_price": 462.77,
                "fill_quantity": 50.0,
                "slippage": 0.12,
                "commission": 1.0,
                "timestamp_ns": 2,
                "trace_type": "entry",
                "metadata_json": json.dumps({"stop_price": 459.54}),
            },
            {
                "backtest_id": "bt-opening",
                "date": date(2026, 3, 23),
                "timestamp": datetime(2026, 3, 23, 9, 50),
                "symbol": "APP",
                "bar_open": 465.2,
                "bar_high": 466.1,
                "bar_low": 464.7,
                "bar_close": 465.9,
                "bar_volume": 95000,
                "action": "sell",
                "signal_value": None,
                "gates_passed": 1,
                "gates_failed": 0,
                "gates_json": json.dumps([{"gate_name": "primary", "passed": True, "reason": "Primary target"}]),
                "order_json": json.dumps({"action": "sell"}),
                "portfolio_state_json": json.dumps({}),
                "indicators_json": json.dumps({}),
                "fill_price": 466.0,
                "fill_quantity": 50.0,
                "slippage": 0.08,
                "commission": 1.0,
                "timestamp_ns": 3,
                "trace_type": "exit",
                "metadata_json": json.dumps({"reason": "primary"}),
            },
        ]
    )


def _ohlcv_frame() -> pl.DataFrame:
    rows = [
        {
            "symbol": "APP",
            "timestamp": datetime(2026, 3, 22, 15, 55),
            "session_date": date(2026, 3, 22),
            "date": date(2026, 3, 22),
            "open": 444.5,
            "high": 445.9,
            "low": 442.0,
            "close": 445.0,
            "volume": 90000,
            "frequency": "5m",
        },
        {
            "symbol": "APP",
            "timestamp": datetime(2026, 3, 23, 4, 30),
            "session_date": date(2026, 3, 23),
            "date": date(2026, 3, 23),
            "open": 450.0,
            "high": 458.0,
            "low": 449.5,
            "close": 457.0,
            "volume": 50000,
            "frequency": "5m",
        },
        {
            "symbol": "APP",
            "timestamp": datetime(2026, 3, 23, 9, 25),
            "session_date": date(2026, 3, 23),
            "date": date(2026, 3, 23),
            "open": 444.9,
            "high": 445.8,
            "low": 444.2,
            "close": 445.2,
            "volume": 80000,
            "frequency": "5m",
        },
        {
            "symbol": "APP",
            "timestamp": datetime(2026, 3, 23, 9, 30),
            "session_date": date(2026, 3, 23),
            "date": date(2026, 3, 23),
            "open": 445.0,
            "high": 463.0,
            "low": 444.8,
            "close": 462.4,
            "volume": 200000,
            "frequency": "5m",
        },
        {
            "symbol": "APP",
            "timestamp": datetime(2026, 3, 23, 9, 35),
            "session_date": date(2026, 3, 23),
            "date": date(2026, 3, 23),
            "open": 462.6,
            "high": 465.0,
            "low": 446.6,
            "close": 464.8,
            "volume": 160000,
            "frequency": "5m",
        },
        {
            "symbol": "APP",
            "timestamp": datetime(2026, 3, 23, 9, 40),
            "session_date": date(2026, 3, 23),
            "date": date(2026, 3, 23),
            "open": 462.77,
            "high": 463.1,
            "low": 462.4,
            "close": 462.9,
            "volume": 120000,
            "frequency": "5m",
        },
        {
            "symbol": "APP",
            "timestamp": datetime(2026, 3, 23, 9, 50),
            "session_date": date(2026, 3, 23),
            "date": date(2026, 3, 23),
            "open": 465.2,
            "high": 466.1,
            "low": 464.7,
            "close": 465.9,
            "volume": 95000,
            "frequency": "5m",
        },
    ]
    return pl.DataFrame(rows)


def test_list_trades_assigns_stable_trade_ids(monkeypatch):
    service = TradeDetailService()
    monkeypatch.setattr(service.storage, "read_results_trades", lambda _: _trade_frame())

    payload = service.list_trades("bt-opening", page=1, page_size=50)

    assert payload["total"] == 1
    assert payload["items"][0]["trade_id"] == "0"
    assert payload["items"][0]["metadata"]["plan"]["entry_time"] == "09:40"


def test_build_trade_detail_adds_opening_strategy_overlays(monkeypatch):
    service = TradeDetailService()
    monkeypatch.setattr(service.storage, "read_results_trades", lambda _: _trade_frame())
    monkeypatch.setattr(service.storage, "read_results_traces", lambda _: _trace_frame())
    monkeypatch.setattr(
        service.storage,
        "read_results_metrics",
        lambda _: {
            "strategy_class_name": "OpeningLong5mNasdaq100",
            "strategy_parameters": {
                "session_close_time": "10:30",
                "reference_session_end_time": "15:55",
                "ranking_time": "09:30",
                "overnight_session_start": "04:00",
                "overnight_session_end": "09:29",
                "ema_period": 200,
                "reward_to_risk": 1.0,
                "split_target_floor": 0.8,
                "yesterday_range_floor": 0.5,
            },
        },
    )
    monkeypatch.setattr(service.data_service, "load_ohlcv", lambda *args, **kwargs: _ohlcv_frame())

    detail = service.build_trade_detail(
        backtest_id="bt-opening",
        trade_id="0",
        config=BacktestConfig(
            start_date=date(2026, 3, 23),
            end_date=date(2026, 3, 23),
            symbols=["APP"],
            frequency="5m",
            timezone="America/New_York",
            session_start="09:30",
            session_end="16:00",
        ),
    )

    line_labels = {line["label"] for line in detail["overlays"]["lines"]}
    zone_labels = {zone["label"] for zone in detail["overlays"]["zones"]}
    series_labels = {series["label"] for series in detail["overlays"]["series"]}
    annotation_titles = {annotation["title"] for annotation in detail["overlays"]["annotations"]}

    assert detail["trade"]["trade_id"] == "0"
    assert detail["window"]["frequency"] == "5m"
    assert len(detail["candles"]) >= 5
    assert {"Overnight High", "Yesterday High", "Primary Target", "Stop"} <= line_labels
    assert "Bullish FVG" in zone_labels
    assert "EMA 200" in series_labels
    assert {"Opening Breakout", "FVG Confirmation", "Trade Exit"} <= annotation_titles


def test_build_trade_detail_handles_timezone_aware_intraday_candles(monkeypatch):
    service = TradeDetailService()

    aware_trades = _trade_frame().with_columns([
        pl.col("entry_timestamp").map_elements(lambda value: value.replace(tzinfo=ET), return_dtype=pl.Datetime("us", time_zone="America/New_York")),
        pl.col("exit_timestamp").map_elements(lambda value: value.replace(tzinfo=ET), return_dtype=pl.Datetime("us", time_zone="America/New_York")),
    ])
    aware_traces = _trace_frame().with_columns(
        pl.col("timestamp").map_elements(lambda value: value.replace(tzinfo=ET), return_dtype=pl.Datetime("us", time_zone="America/New_York"))
    )
    aware_ohlcv = _ohlcv_frame().with_columns(
        pl.col("timestamp").map_elements(lambda value: value.replace(tzinfo=ET), return_dtype=pl.Datetime("us", time_zone="America/New_York"))
    )

    monkeypatch.setattr(service.storage, "read_results_trades", lambda _: aware_trades)
    monkeypatch.setattr(service.storage, "read_results_traces", lambda _: aware_traces)
    monkeypatch.setattr(
        service.storage,
        "read_results_metrics",
        lambda _: {
            "strategy_class_name": "OpeningLong5mNasdaq100",
            "strategy_parameters": {"session_close_time": "10:30"},
        },
    )
    monkeypatch.setattr(service.data_service, "load_ohlcv", lambda *args, **kwargs: aware_ohlcv)

    detail = service.build_trade_detail(
        backtest_id="bt-opening",
        trade_id="0",
        config=BacktestConfig(
            start_date=date(2026, 3, 23),
            end_date=date(2026, 3, 23),
            symbols=["APP"],
            frequency="5m",
            timezone="America/New_York",
            session_start="09:30",
            session_end="10:30",
        ),
    )

    assert detail["window"]["session_start"].endswith("-04:00")
    assert detail["window"]["session_end"].endswith("-04:00")
    assert len(detail["candles"]) >= 5
