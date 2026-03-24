from datetime import date, datetime

import polars as pl

from engine.simulation.base import BacktestResult
from engine.types import BacktestConfig, TradeRecord


def test_to_trades_dataframe_serializes_metadata_for_parquet_storage():
    result = BacktestResult(
        backtest_id="bt-1",
        config=BacktestConfig(start_date=date(2020, 1, 2), end_date=date(2020, 1, 2)),
        trades=[
            TradeRecord(
                symbol="AAPL",
                entry_date=date(2020, 1, 2),
                exit_date=date(2020, 1, 2),
                entry_timestamp=datetime(2020, 1, 2, 9, 40),
                exit_timestamp=datetime(2020, 1, 2, 9, 50),
                action="long",
                quantity=50,
                entry_price=100.0,
                exit_price=102.0,
                pnl=100.0,
                pnl_pct=0.02,
                hold_period=0,
                hold_minutes=10,
                slippage=0.05,
                commission=0.5,
                exit_reason="primary",
                metadata={"plan": {"rank": 1}, "exit_fills": [{"quantity": 50, "price": 102.0}]},
            )
        ],
    )

    frame = result.to_trades_dataframe()

    assert frame.schema["metadata"] == pl.Utf8
    assert frame["metadata"][0] == (
        '{"exit_fills": [{"price": 102.0, "quantity": 50}], "plan": {"rank": 1}}'
    )
