"""Tests for the intraday opening-long strategy path."""

from datetime import date, datetime

import polars as pl

from engine.data.parquet_provider import ParquetDataProvider
from engine.simulation.event_driven import EventDrivenEngine
from engine.strategy.opening_long import OpeningLong5mNasdaq100
from engine.types import BacktestConfig


def test_parquet_provider_preserves_intraday_timestamps(tmp_path):
    """Saving and loading 5-minute bars should retain timestamp/session_date fields."""
    provider = ParquetDataProvider(str(tmp_path))
    frame = pl.DataFrame([
        {
            "timestamp": datetime(2020, 1, 2, 9, 30),
            "symbol": "APP",
            "open": 100.0,
            "high": 101.0,
            "low": 99.5,
            "close": 100.5,
            "volume": 1_000_000,
        },
        {
            "timestamp": datetime(2020, 1, 2, 9, 35),
            "symbol": "APP",
            "open": 100.5,
            "high": 101.5,
            "low": 100.1,
            "close": 101.0,
            "volume": 900_000,
        },
    ])
    provider.save_symbol_data("APP", frame, "5m")

    loaded = provider.load(
        ["APP"],
        datetime(2020, 1, 2, 9, 30),
        datetime(2020, 1, 2, 9, 35),
        "5m",
    )

    assert loaded.height == 2
    assert "timestamp" in loaded.columns
    assert "session_date" in loaded.columns
    assert loaded["session_date"].to_list() == [date(2020, 1, 2), date(2020, 1, 2)]


def test_intraday_engine_runs_opening_strategy_end_to_end():
    """The intraday engine should screen candidates and complete a trade."""
    strategy = OpeningLong5mNasdaq100(ema_period=5, warmup_period=5, max_setups_per_day=2)
    config = BacktestConfig(
        start_date=date(2020, 1, 2),
        end_date=date(2020, 1, 2),
        symbols=["APP", "PLTR"],
        frequency="5m",
        start_datetime=datetime(2020, 1, 2, 4, 0),
        end_datetime=datetime(2020, 1, 2, 10, 30),
        universe_mode="static",
        session_end="10:30",
    )
    engine = EventDrivenEngine(config, strategy, backtest_id="intraday_test")

    result = engine.run(_intraday_fixture())
    research = result.metrics["intraday_research"]["summary"]

    assert len(result.trades) == 1
    assert result.trades[0].symbol == "APP"
    assert result.trades[0].exit_reason == "primary"
    assert research["candidate_count"] == 2
    assert research["selected_count"] == 1
    assert result.traces_df is not None
    assert len(result.traces_df) >= 2


def test_intraday_engine_respects_window_with_timezone_aware_parquet_data(tmp_path):
    """Warmup bars may be loaded, but trade-plan execution should only run inside the requested window."""
    provider = ParquetDataProvider(str(tmp_path))
    fixture = _intraday_fixture()
    provider.save_symbol_data("APP", fixture.filter(pl.col("symbol") == "APP"), "5m")
    provider.save_symbol_data("PLTR", fixture.filter(pl.col("symbol") == "PLTR"), "5m")

    loaded = provider.load(
        ["APP", "PLTR"],
        datetime(2020, 1, 1, 15, 35),
        datetime(2020, 1, 2, 15, 55),
        "5m",
    )
    strategy = OpeningLong5mNasdaq100(ema_period=5, warmup_period=5, max_setups_per_day=2)
    config = BacktestConfig(
        start_date=date(2020, 1, 2),
        end_date=date(2020, 1, 2),
        symbols=["APP", "PLTR"],
        frequency="5m",
        start_datetime=datetime(2020, 1, 2, 4, 0),
        end_datetime=datetime(2020, 1, 2, 10, 30),
        universe_mode="static",
        session_end="10:30",
    )

    result = EventDrivenEngine(config, strategy, backtest_id="intraday_window").run(loaded)

    assert {point["date"] for point in result.equity_curve} == {date(2020, 1, 2)}
    assert set(result.traces_df["date"].to_list()) == {date(2020, 1, 2)}


def test_parquet_provider_save_merges_incremental_intraday_ranges(tmp_path):
    provider = ParquetDataProvider(str(tmp_path))

    provider.save_symbol_data(
        "APP",
        pl.DataFrame([
            {
                "timestamp": datetime(2020, 1, 2, 9, 30),
                "symbol": "APP",
                "open": 100.0,
                "high": 101.0,
                "low": 99.0,
                "close": 100.5,
                "volume": 1_000,
            }
        ]),
        "5m",
    )
    provider.save_symbol_data(
        "APP",
        pl.DataFrame([
            {
                "timestamp": datetime(2020, 1, 2, 9, 35),
                "symbol": "APP",
                "open": 100.5,
                "high": 101.5,
                "low": 100.0,
                "close": 101.0,
                "volume": 1_100,
            }
        ]),
        "5m",
    )

    loaded = provider.load(
        ["APP"],
        datetime(2020, 1, 2, 9, 30),
        datetime(2020, 1, 2, 9, 35),
        "5m",
    )

    assert loaded.height == 2
    assert loaded["timestamp"].dt.strftime("%H:%M").to_list() == ["09:30", "09:35"]


def _intraday_fixture() -> pl.DataFrame:
    rows = []
    rows.extend(_symbol_rows("APP", 95.0, 100.0, 90.0, valid_setup=True))
    rows.extend(_symbol_rows("PLTR", 58.0, 60.0, 55.0, valid_setup=False))
    return pl.DataFrame(rows).sort(["timestamp", "symbol"])


def _symbol_rows(symbol: str, previous_close: float, previous_high: float, previous_low: float, valid_setup: bool) -> list[dict]:
    prev_day = date(2020, 1, 1)
    current_day = date(2020, 1, 2)
    rows: list[dict] = []

    prev_bars = [
        (15, 35, previous_low + 2.0, previous_low + 4.0, previous_low + 1.0, previous_low + 3.0),
        (15, 40, previous_low + 3.0, previous_low + 5.0, previous_low + 2.0, previous_low + 4.0),
        (15, 45, previous_low + 4.0, previous_low + 7.0, previous_low + 3.0, previous_low + 6.0),
        (15, 50, previous_low + 6.0, previous_low + 8.0, previous_low + 5.0, previous_low + 7.0),
        (15, 55, previous_close + 2.0, previous_high, previous_low, previous_close),
    ]
    for hour, minute, open_p, high_p, low_p, close_p in prev_bars:
        rows.append(_bar(symbol, prev_day, hour, minute, open_p, high_p, low_p, close_p))

    overnight = [
        (4, 0, previous_close + 1.0, previous_close + 2.0, previous_close, previous_close + 1.5),
        (4, 5, previous_close + 1.2, previous_close + 2.2, previous_close + 0.8, previous_close + 1.8),
        (4, 10, previous_close + 1.4, previous_close + 3.0, previous_close + 1.0, previous_close + 2.0),
    ]
    for hour, minute, open_p, high_p, low_p, close_p in overnight:
        rows.append(_bar(symbol, current_day, hour, minute, open_p, high_p, low_p, close_p))

    if valid_setup:
        setup = [
            (9, 25, previous_close + 1.0, previous_close + 2.0, previous_close, previous_close + 1.5),
            (9, 30, previous_close + 2.0, previous_close + 6.5, previous_close + 2.0, previous_close + 6.0),
            (9, 35, previous_close + 5.7, previous_close + 6.6, previous_close + 5.6, previous_close + 6.2),
            (9, 40, previous_close + 6.0, previous_close + 6.2, previous_close + 5.8, previous_close + 5.9),
            (9, 45, previous_close + 5.9, previous_close + 7.2, previous_close + 5.8, previous_close + 6.8),
            (10, 30, previous_close + 6.4, previous_close + 6.5, previous_close + 6.1, previous_close + 6.3),
        ]
    else:
        setup = [
            (9, 25, previous_close + 1.0, previous_close + 2.0, previous_close + 0.5, previous_close + 1.2),
            (9, 30, previous_close + 2.0, previous_close + 4.0, previous_close + 1.8, previous_close + 3.5),
            (9, 35, previous_close + 3.5, previous_close + 4.2, previous_close + 3.2, previous_close + 3.8),
            (9, 40, previous_close + 3.9, previous_close + 4.0, previous_close + 1.0, previous_close + 2.0),
            (9, 45, previous_close + 2.1, previous_close + 2.5, previous_close + 1.7, previous_close + 2.0),
            (10, 30, previous_close + 2.0, previous_close + 2.1, previous_close + 1.8, previous_close + 1.9),
        ]
    for hour, minute, open_p, high_p, low_p, close_p in setup:
        rows.append(_bar(symbol, current_day, hour, minute, open_p, high_p, low_p, close_p))

    return rows


def _bar(symbol: str, session_date: date, hour: int, minute: int, open_p: float, high_p: float, low_p: float, close_p: float) -> dict:
    timestamp = datetime(session_date.year, session_date.month, session_date.day, hour, minute)
    return {
        "timestamp": timestamp,
        "session_date": session_date,
        "date": session_date,
        "symbol": symbol,
        "open": open_p,
        "high": high_p,
        "low": low_p,
        "close": close_p,
        "volume": 1_000_000,
        "adj_close": close_p,
        "adj_factor": 1.0,
        "dividend": 0.0,
        "split_factor": 1.0,
    }
