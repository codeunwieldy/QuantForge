"""Test fixtures and configuration."""

import asyncio
from datetime import date
from typing import AsyncGenerator
from uuid import uuid4

import numpy as np
import polars as pl
import pytest
import pytest_asyncio

from engine.strategy.ir import BaseStrategy, SignalFrame, StrategyData
from engine.types import BacktestConfig


@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for the test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def sample_config() -> BacktestConfig:
    """Create a sample backtest configuration."""
    return BacktestConfig(
        start_date=date(2020, 1, 2),
        end_date=date(2020, 12, 31),
        symbols=["AAPL", "MSFT"],
        initial_capital=1_000_000.0,
        commission_value=0.005,
        slippage_value=5.0,
        max_position_pct=0.1,
    )


@pytest.fixture
def sample_ohlcv_data() -> pl.DataFrame:
    """Generate sample OHLCV data for testing."""
    np.random.seed(42)
    dates = pl.date_range(date(2020, 1, 2), date(2020, 12, 31), eager=True)
    # Filter to business days (rough approximation)
    dates = [d for d in dates if d.weekday() < 5]

    rows = []
    for symbol, base_price in [("AAPL", 300.0), ("MSFT", 160.0)]:
        price = base_price
        for d in dates:
            daily_return = np.random.normal(0.0005, 0.02)
            price *= (1 + daily_return)
            open_p = price * (1 + np.random.uniform(-0.005, 0.005))
            high_p = price * (1 + abs(np.random.normal(0, 0.01)))
            low_p = price * (1 - abs(np.random.normal(0, 0.01)))
            close_p = price
            volume = int(np.random.uniform(5_000_000, 50_000_000))

            rows.append({
                "date": d,
                "symbol": symbol,
                "open": round(open_p, 2),
                "high": round(max(high_p, open_p, close_p), 2),
                "low": round(min(low_p, open_p, close_p), 2),
                "close": round(close_p, 2),
                "volume": volume,
                "adj_close": round(close_p, 2),
                "adj_factor": 1.0,
                "dividend": 0.0,
                "split_factor": 1.0,
            })

    return pl.DataFrame(rows).sort(["date", "symbol"])


class SimpleMomentumStrategy(BaseStrategy):
    """Simple momentum strategy for testing."""
    lookback: int = 20
    warmup_period: int = 20
    entry_threshold: float = 0.01
    exit_threshold: float = -0.01

    def generate_signals(self, data: StrategyData) -> SignalFrame:
        if data.symbol is None:
            return SignalFrame(signal=0.0)

        ohlcv = data.ohlcv
        if len(ohlcv) < self.lookback:
            return SignalFrame(signal={data.symbol: 0.0})

        closes = ohlcv["close"].to_list()
        idx = min(data.current_bar_idx, len(closes) - 1)

        if idx < self.lookback:
            return SignalFrame(signal={data.symbol: 0.0})

        current = closes[idx]
        past = closes[idx - self.lookback]

        if past > 0:
            momentum = (current - past) / past
        else:
            momentum = 0.0

        return SignalFrame(signal={data.symbol: momentum})


@pytest.fixture
def simple_strategy() -> SimpleMomentumStrategy:
    """Create a simple momentum strategy for testing."""
    return SimpleMomentumStrategy()
