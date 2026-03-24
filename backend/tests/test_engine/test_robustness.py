"""Tests for robustness analytics."""

import numpy as np

from engine.analytics.robustness import monte_carlo_bootstrap


def test_monte_carlo_bootstrap_produces_variable_paths_and_bands():
    rng = np.random.default_rng(42)
    returns = rng.normal(0.0008, 0.012, size=252)

    result = monte_carlo_bootstrap(
        returns,
        n_simulations=200,
        initial_capital=1_000_000.0,
        block_size=10,
    )

    sharpe_distribution = result["sharpe_distribution"]

    assert len(sharpe_distribution) == 200
    assert len({round(value, 6) for value in sharpe_distribution}) > 10
    assert len(result["equity_ci_5"]) == len(returns) + 1
    assert len(result["equity_ci_50"]) == len(returns) + 1
    assert len(result["equity_ci_95"]) == len(returns) + 1
    assert len(result["sample_paths"]) == 24
    assert all(len(path) == len(returns) + 1 for path in result["sample_paths"])
    assert len(result["terminal_values"]) == 200
    assert result["terminal_value_ci_95"] >= result["terminal_value_ci_50"] >= result["terminal_value_ci_5"]
    assert 0.0 <= result["probability_negative_sharpe"] <= 1.0
    assert 0.0 <= result["probability_terminal_loss"] <= 1.0
