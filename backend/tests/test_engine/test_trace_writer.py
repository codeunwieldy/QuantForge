from datetime import date, datetime

import polars as pl

from engine.trace.trace_schema import DecisionTrace, GateResult, OrderDecision
from engine.trace.trace_writer import TraceWriter


def test_traces_to_dataframe_uses_stable_schema_for_mixed_runtime_rows():
    traces = [
        DecisionTrace(
            backtest_id="bt-1",
            date=date(2025, 2, 13),
            timestamp=datetime(2025, 2, 13, 9, 40),
            symbol="INTC",
            bar_open=23.10,
            bar_high=23.82,
            bar_low=23.05,
            bar_close=23.80,
            bar_volume=1000,
            gates=[GateResult("entry_bar_available", True, "09:45 entry bar is available")],
            order=OrderDecision(action="buy", quantity=None, fill_price=None),
            portfolio_state={"cash": 1_000_000.0},
            indicators={"ema_200": 19.0},
            timestamp_ns=1,
            trace_type="screen",
            metadata={"rank": 6},
        ),
        DecisionTrace(
            backtest_id="bt-1",
            date=date(2025, 2, 13),
            timestamp=datetime(2025, 2, 13, 9, 45),
            symbol="INTC",
            bar_open=23.82,
            bar_high=23.90,
            bar_low=23.79,
            bar_close=23.88,
            bar_volume=1400,
            gates=[GateResult("entry_window", True, "Entered on the 09:45 open")],
            order=OrderDecision(
                action="buy",
                quantity=58.0,
                price=23.88,
                fill_price=23.821905,
                fill_quantity=58.0,
                slippage=0.001905,
                commission=0.29,
            ),
            portfolio_state={"cash": 998_618.038},
            indicators={},
            timestamp_ns=2,
            trace_type="entry",
            metadata={"stop_price": 22.10},
        ),
    ]

    frame = TraceWriter.traces_to_dataframe(traces)

    assert frame.shape == (2, len(frame.columns))
    assert frame.schema["bar_open"] == pl.Float64
    assert frame.schema["fill_price"] == pl.Float64
    assert frame.schema["bar_volume"] == pl.Int64
    assert frame["fill_price"].to_list() == [None, 23.821905]
