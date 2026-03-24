"""Tests for factor analytics with small universes."""

import numpy as np

from engine.analytics.factor import compute_factor_analytics


def test_factor_analytics_handles_two_symbol_universe():
    signal_values = np.array(
        [
            [0.10, -0.10],
            [0.25, -0.15],
            [-0.05, 0.08],
            [0.12, -0.07],
        ],
        dtype=np.float64,
    )
    forward_returns = np.array(
        [
            [0.02, -0.01],
            [0.01, -0.02],
            [-0.01, 0.02],
            [0.03, -0.01],
        ],
        dtype=np.float64,
    )

    result = compute_factor_analytics(
        signal_values=signal_values,
        forward_returns=forward_returns,
        dates=["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07"],
    )

    assert result["cross_sectional_breadth"] == 2.0
    assert result["effective_quantiles"] == 2
    assert len(result["ic_series"]) == 4
    assert any(entry["ic"] != 0.0 for entry in result["ic_series"])
    assert len(result["quantile_returns"]) == 2
    assert result["quantile_returns"][1]["avg_return"] > result["quantile_returns"][0]["avg_return"]
    assert result["quantile_spread"] > 0
