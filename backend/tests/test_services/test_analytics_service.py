"""Tests for robustness analytics payload enrichment."""

from datetime import date, timedelta
from math import inf, nan

import polars as pl

from app.services.analytics_service import AnalyticsService, normalize_metrics_payload, recompute_period_metrics_from_equity_curve


class FakeStorage:
    def __init__(self, metrics: dict, portfolio_df: pl.DataFrame):
        self.metrics = metrics
        self.portfolio_df = portfolio_df

    def read_results_metrics(self, backtest_id: str) -> dict:
        return self.metrics

    def read_results_portfolio(self, backtest_id: str) -> pl.DataFrame:
        return self.portfolio_df


def build_portfolio_df() -> pl.DataFrame:
    start = date(2020, 1, 2)
    equity = 1_000_000.0
    rows = []
    for index in range(80):
        daily_return = 0.001 if index % 2 == 0 else -0.0004
        equity *= 1 + daily_return
        rows.append(
            {
                "date": start + timedelta(days=index),
                "total_value": equity,
            }
        )
    return pl.DataFrame(rows)


def test_get_robustness_analysis_includes_chart_payloads():
    service = object.__new__(AnalyticsService)
    service.storage = FakeStorage(
        metrics={"sharpe_ratio": 1.2, "skewness": 0.1, "kurtosis": 0.2},
        portfolio_df=build_portfolio_df(),
    )

    result = service.get_robustness_analysis("bt-robust")

    assert "monte_carlo_equity_bands" in result
    assert len(result["monte_carlo_equity_bands"]) > 10
    assert "observed_equity" in result["monte_carlo_equity_bands"][0]
    assert "monte_carlo_sample_paths" in result
    assert result["monte_carlo_sample_paths"]
    assert "path_1" in result["monte_carlo_sample_paths"][0]
    assert "monte_carlo_terminal_values" in result
    assert result["monte_carlo_terminal_values"]
    assert "monte_carlo_observed_sharpe" in result
    assert "block_bootstrap_sharpe_distribution" in result
    assert isinstance(result["stress_test_results"], list)
    assert result["stress_test_results"]


def test_normalize_metrics_payload_sanitizes_non_finite_numbers():
    normalized = normalize_metrics_payload(
        {
            "skewness": nan,
            "kurtosis": inf,
            "monthly_returns": [{"period": "(2025, 2)", "return": nan}],
            "nested": {"value": float("-inf")},
        }
    )

    assert normalized["skewness"] is None
    assert normalized["kurtosis"] is None
    assert normalized["monthly_returns"] == [{"period": "2025-02", "return": None}]
    assert normalized["nested"]["value"] is None


def test_recompute_period_metrics_sanitizes_live_equity_metrics():
    metrics = {"skewness": nan, "monthly_returns": []}
    equity_curve = [
        {"date": "2025-01-02", "equity": 100_000.0},
        {"date": "2025-01-03", "equity": 101_000.0},
    ]

    recomputed = recompute_period_metrics_from_equity_curve(metrics, equity_curve)

    assert recomputed["skewness"] is None
    assert recomputed["monthly_returns"]
