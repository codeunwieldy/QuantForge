"""Tests for performance metrics computation."""

from datetime import date

import numpy as np
import pytest

from engine.analytics.performance import compute_performance_metrics, compute_periodic_returns


class TestPerformanceMetrics:
    """Tests for the performance metrics module."""

    def test_basic_metrics(self):
        """Test computation of basic performance metrics."""
        equity_curve = [
            {"date": f"2020-01-{i:02d}", "equity": 1_000_000 * (1 + 0.001 * i)}
            for i in range(1, 252)
        ]
        trades = [{"pnl": 100}, {"pnl": -50}, {"pnl": 200}, {"pnl": -30}]

        metrics = compute_performance_metrics(equity_curve, trades)

        assert metrics["total_return"] > 0
        assert metrics["sharpe_ratio"] > 0
        assert metrics["win_rate"] == 0.5
        assert metrics["total_trades"] == 4

    def test_empty_input(self):
        """Test with empty inputs."""
        metrics = compute_performance_metrics([], [])
        assert metrics["total_return"] == 0.0
        assert metrics["sharpe_ratio"] == 0.0

    def test_all_winning_trades(self):
        """Test with all winning trades."""
        equity_curve = [
            {"date": f"2020-01-{i:02d}", "equity": 1_000_000 + i * 1000}
            for i in range(50)
        ]
        trades = [{"pnl": 1000} for _ in range(10)]

        metrics = compute_performance_metrics(equity_curve, trades)

        assert metrics["win_rate"] == 1.0
        assert metrics["longest_losing_streak"] == 0

    def test_drawdown_computation(self):
        """Test max drawdown computation."""
        # Equity goes up then down
        equity_curve = [
            {"date": "2020-01-01", "equity": 1_000_000},
            {"date": "2020-01-02", "equity": 1_100_000},
            {"date": "2020-01-03", "equity": 900_000},  # 18.2% drawdown from peak
            {"date": "2020-01-04", "equity": 950_000},
        ]

        metrics = compute_performance_metrics(equity_curve, [])

        assert metrics["max_drawdown"] < 0
        assert abs(metrics["max_drawdown"] - (-0.1818)) < 0.01

    def test_compute_periodic_returns_uses_period_endpoints(self):
        """Monthly returns should use each month's first/last equity and stable labels."""
        equity_curve = [
            {"date": date(2020, 1, 2), "equity": 100.0},
            {"date": date(2020, 1, 31), "equity": 110.0},
            {"date": date(2020, 2, 3), "equity": 120.0},
            {"date": date(2020, 2, 28), "equity": 90.0},
            {"date": date(2021, 1, 4), "equity": 99.0},
            {"date": date(2021, 1, 29), "equity": 108.9},
        ]

        monthly = compute_periodic_returns(equity_curve, "month")
        yearly = compute_periodic_returns(equity_curve, "year")

        assert monthly == [
            {"period": "2020-01", "return": pytest.approx(0.10)},
            {"period": "2020-02", "return": pytest.approx(-0.25)},
            {"period": "2021-01", "return": pytest.approx(0.10)},
        ]
        assert yearly == [
            {"year": 2020, "return": pytest.approx(-0.10)},
            {"year": 2021, "return": pytest.approx(0.10)},
        ]
