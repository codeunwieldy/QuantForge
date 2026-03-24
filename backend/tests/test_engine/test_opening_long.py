"""Tests for the 5-minute opening long intraday strategy path."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import polars as pl

from engine.data.parquet_provider import ParquetDataProvider
from engine.simulation.event_driven import EventDrivenEngine
from engine.strategy.features import compute_all_indicators
from engine.strategy.ir import StrategyData
from engine.strategy.opening_long import OpeningLong5mNasdaq100
from engine.types import BacktestConfig


def test_opening_long_strategy_generates_a_single_trade_plan():
    market_data = build_intraday_fixture(stop_on_entry_bar=False)
    current_timestamp = datetime(2020, 1, 3, 9, 35)
    strategy = OpeningLong5mNasdaq100()

    strategy_data = StrategyData(
        ohlcv=market_data,
        all_ohlcv=market_data,
        indicators={
            symbol: compute_all_indicators(market_data, symbol)
            for symbol in market_data["symbol"].unique().to_list()
        },
        current_timestamp=current_timestamp,
        session_date=current_timestamp.date(),
        universe_metadata={"symbols": ["AAPL", "MSFT"]},
        current_bar_snapshot={
            row["symbol"]: row
            for row in market_data.filter(pl.col("timestamp") == current_timestamp).to_dicts()
        },
    )

    frame = strategy.generate_trade_plans(strategy_data)

    assert len(frame.evaluations) == 2
    assert len(frame.plans) == 1
    assert frame.plans[0].symbol == "AAPL"
    assert frame.plans[0].activation_timestamp == datetime(2020, 1, 3, 9, 40)
    assert any(evaluation.symbol == "MSFT" and evaluation.planned_action == "block" for evaluation in frame.evaluations)


def test_event_driven_engine_uses_stop_first_when_target_and_stop_hit_same_bar():
    market_data = build_intraday_fixture(stop_on_entry_bar=True)
    strategy = OpeningLong5mNasdaq100()
    config = BacktestConfig(
        start_date=date(2020, 1, 3),
        end_date=date(2020, 1, 3),
        symbols=["AAPL", "MSFT"],
        frequency="5m",
        start_datetime=datetime(2020, 1, 3, 4, 0),
        end_datetime=datetime(2020, 1, 3, 10, 30),
        universe_mode="static",
        session_end="10:30",
    )

    engine = EventDrivenEngine(config, strategy, backtest_id="opening_long_stop_first")
    result = engine.run(market_data)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.symbol == "AAPL"
    assert trade.exit_reason == "stop_loss"
    assert trade.entry_timestamp == datetime(2020, 1, 3, 9, 40)
    assert result.metrics["intraday_research"]["summary"]["selected_count"] == 1
    assert {"screen", "entry", "exit"} <= set(result.traces_df["trace_type"].to_list())
    assert {point["date"] for point in result.equity_curve} == {date(2020, 1, 3)}
    assert set(result.traces_df["date"].to_list()) == {date(2020, 1, 3)}


def test_parquet_provider_preserves_intraday_timestamps(tmp_path):
    market_data = build_intraday_fixture(stop_on_entry_bar=False)
    provider = ParquetDataProvider(str(tmp_path))
    aapl = market_data.filter(pl.col("symbol") == "AAPL")

    provider.save_symbol_data("AAPL", aapl, "5m")
    loaded = provider.load(
        ["AAPL"],
        datetime(2020, 1, 3, 9, 25),
        datetime(2020, 1, 3, 9, 45),
        "5m",
    )

    assert loaded["timestamp"].dtype == pl.Datetime
    assert loaded["session_date"].dtype == pl.Date
    assert loaded["date"].dtype == pl.Date
    market_tz = ZoneInfo("America/New_York")
    assert loaded["timestamp"].min() == datetime(2020, 1, 3, 9, 25, tzinfo=market_tz)
    assert loaded["timestamp"].max() == datetime(2020, 1, 3, 9, 45, tzinfo=market_tz)


def test_opening_long_reports_parameter_changes_against_the_template():
    class TunedOpeningLong(OpeningLong5mNasdaq100):
        ranking_top_n = 15
        session_close_time = "10:30"
        reward_to_risk = 1.5

    strategy = TunedOpeningLong()
    changes = strategy.get_parameter_changes()

    assert {item["name"] for item in changes} == {"ranking_top_n", "reward_to_risk"}
    assert strategy.get_parameter_baseline_name() == "OpeningLong5mNasdaq100"


def build_intraday_fixture(stop_on_entry_bar: bool) -> pl.DataFrame:
    rows = []
    rows.extend(build_history("AAPL", 98.0))
    rows.extend(build_history("MSFT", 198.0))
    rows.extend(build_opening_day("AAPL", prev_high=103.6, overnight_high=101.9, stop_on_entry_bar=stop_on_entry_bar))
    rows.extend(build_opening_day("MSFT", prev_high=205.0, overnight_high=206.0, stop_on_entry_bar=False, qualifies=False))
    return pl.DataFrame(rows).sort(["timestamp", "symbol"])


def build_history(symbol: str, start_price: float) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    price = start_price
    for session_date in (date(2019, 12, 31), date(2020, 1, 2)):
        for index, timestamp in enumerate(iter_session(session_date, time(9, 30), time(15, 55))):
            open_price = price
            close_price = open_price + 0.02 + (index % 3) * 0.005
            high = close_price + 0.06
            low = open_price - 0.05
            price = close_price
            rows.append(make_row(symbol, timestamp, open_price, high, low, close_price, 100_000))
    return rows


def build_opening_day(
    symbol: str,
    prev_high: float,
    overnight_high: float,
    stop_on_entry_bar: bool,
    qualifies: bool = True,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    current_date = date(2020, 1, 3)

    premarket_price = prev_high - 1.5
    for timestamp in iter_session(current_date, time(4, 0), time(9, 20)):
        open_price = premarket_price
        close_price = open_price + 0.03
        high = max(close_price + 0.05, overnight_high - 0.2)
        low = open_price - 0.04
        premarket_price = close_price
        rows.append(make_row(symbol, timestamp, open_price, high, low, close_price, 40_000))

    if qualifies:
        rows.extend(
            [
                make_row(symbol, datetime(2020, 1, 3, 9, 25), 101.2, 101.4, 101.1, 101.3, 50_000),
                make_row(symbol, datetime(2020, 1, 3, 9, 30), 101.4, 104.8, 101.4, 104.5, 300_000),
                make_row(symbol, datetime(2020, 1, 3, 9, 35), 104.0, 104.6, 103.9, 104.4, 220_000),
                make_row(symbol, datetime(2020, 1, 3, 9, 40), 104.2, 104.3, 104.0, 104.1, 180_000),
            ]
        )
        if stop_on_entry_bar:
            rows.append(make_row(symbol, datetime(2020, 1, 3, 9, 45), 104.1, 105.2, 103.0, 104.0, 260_000))
        else:
            rows.append(make_row(symbol, datetime(2020, 1, 3, 9, 45), 104.1, 105.2, 104.0, 104.8, 260_000))
            rows.append(make_row(symbol, datetime(2020, 1, 3, 9, 50), 104.8, 105.3, 104.6, 105.0, 250_000))
    else:
        rows.extend(
            [
                make_row(symbol, datetime(2020, 1, 3, 9, 25), 203.2, 203.5, 203.0, 203.3, 50_000),
                make_row(symbol, datetime(2020, 1, 3, 9, 30), 203.4, 204.1, 203.0, 203.8, 150_000),
                make_row(symbol, datetime(2020, 1, 3, 9, 35), 203.8, 204.0, 203.1, 203.2, 120_000),
                make_row(symbol, datetime(2020, 1, 3, 9, 40), 203.2, 203.4, 202.4, 202.7, 110_000),
                make_row(symbol, datetime(2020, 1, 3, 9, 45), 202.8, 203.0, 202.2, 202.4, 100_000),
            ]
        )

    return rows


def iter_session(session_date: date, start: time, end: time):
    current = datetime.combine(session_date, start)
    end_dt = datetime.combine(session_date, end)
    while current <= end_dt:
        yield current
        current += timedelta(minutes=5)


def make_row(symbol: str, timestamp: datetime, open_price: float, high: float, low: float, close: float, volume: int):
    return {
        "timestamp": timestamp,
        "session_date": timestamp.date(),
        "date": timestamp.date(),
        "symbol": symbol,
        "open": round(open_price, 4),
        "high": round(high, 4),
        "low": round(low, 4),
        "close": round(close, 4),
        "volume": volume,
        "adj_close": round(close, 4),
        "adj_factor": 1.0,
        "dividend": 0.0,
        "split_factor": 1.0,
    }
