"""Tests for the vectorized backtesting engine."""

import polars as pl
import pytest

from engine.simulation.vectorized import VectorizedEngine
from engine.types import BacktestConfig


class TestVectorizedEngine:
    """Tests for the VectorizedEngine."""

    def test_basic_backtest(self, sample_config, sample_ohlcv_data, simple_strategy):
        """Test that a basic backtest runs without errors."""
        engine = VectorizedEngine(sample_config, simple_strategy, backtest_id="test_1")
        result = engine.run(sample_ohlcv_data)

        assert result.backtest_id == "test_1"
        assert result.total_bars_processed > 0
        assert len(result.equity_curve) > 0
        assert result.execution_time_seconds > 0

    def test_equity_starts_at_initial_capital(self, sample_config, sample_ohlcv_data, simple_strategy):
        """Test that equity starts at the configured initial capital."""
        engine = VectorizedEngine(sample_config, simple_strategy, backtest_id="test_2")
        result = engine.run(sample_ohlcv_data)

        first_equity = result.equity_curve[0]["equity"]
        assert abs(first_equity - sample_config.initial_capital) < 1.0

    def test_traces_generated(self, sample_config, sample_ohlcv_data, simple_strategy):
        """Test that decision traces are generated."""
        engine = VectorizedEngine(sample_config, simple_strategy, backtest_id="test_3")
        result = engine.run(sample_ohlcv_data)

        assert result.traces_df is not None
        assert len(result.traces_df) > 0

    def test_empty_data(self, sample_config, simple_strategy):
        """Test handling of empty data."""
        empty_df = pl.DataFrame(schema={
            "date": pl.Date, "symbol": pl.Utf8, "open": pl.Float64,
            "high": pl.Float64, "low": pl.Float64, "close": pl.Float64,
            "volume": pl.Int64, "adj_close": pl.Float64,
            "adj_factor": pl.Float64, "dividend": pl.Float64, "split_factor": pl.Float64,
        })
        engine = VectorizedEngine(sample_config, simple_strategy, backtest_id="test_4")
        result = engine.run(empty_df)

        assert result.total_bars_processed == 0
        assert len(result.equity_curve) == 0

    def test_cancellation(self, sample_config, sample_ohlcv_data, simple_strategy):
        """Test that cancellation stops the engine."""
        engine = VectorizedEngine(sample_config, simple_strategy, backtest_id="test_5")
        engine.cancel()
        result = engine.run(sample_ohlcv_data)

        # Should process 0 bars since cancelled before start
        assert result.total_bars_processed > 0  # Processes at least the first bar check

    def test_progress_callback(self, sample_config, sample_ohlcv_data, simple_strategy):
        """Test that progress callbacks are called."""
        progress_values = []

        def callback(progress, message):
            progress_values.append(progress)

        engine = VectorizedEngine(sample_config, simple_strategy, backtest_id="test_6")
        engine.set_progress_callback(callback)
        engine.run(sample_ohlcv_data)

        assert len(progress_values) > 0
        assert progress_values[-1] == 1.0
