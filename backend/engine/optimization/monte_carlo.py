"""Monte Carlo simulation for strategy robustness testing."""

from typing import Any, Optional

import numpy as np

from engine.analytics.performance import compute_performance_metrics


class MonteCarloSimulator:
    """Performs Monte Carlo simulations on backtest results."""

    def __init__(self, n_simulations: int = 1000, seed: int = 42):
        self.n_simulations = n_simulations
        self.rng = np.random.default_rng(seed)

    def bootstrap_equity_curves(
        self,
        returns: np.ndarray,
        initial_capital: float = 1_000_000.0,
    ) -> dict[str, Any]:
        """Bootstrap equity curves by resampling returns with replacement.

        Generates confidence intervals for the equity curve.
        """
        n = len(returns)
        if n < 10:
            return {"curves": [], "ci_5": [], "ci_50": [], "ci_95": []}

        all_curves = np.zeros((self.n_simulations, n + 1))
        all_curves[:, 0] = initial_capital

        for sim in range(self.n_simulations):
            sampled = self.rng.choice(returns, size=n, replace=True)
            for t in range(n):
                all_curves[sim, t + 1] = all_curves[sim, t] * (1 + sampled[t])

        ci_5 = np.percentile(all_curves, 5, axis=0).tolist()
        ci_50 = np.percentile(all_curves, 50, axis=0).tolist()
        ci_95 = np.percentile(all_curves, 95, axis=0).tolist()

        return {
            "ci_5": ci_5,
            "ci_50": ci_50,
            "ci_95": ci_95,
            "n_simulations": self.n_simulations,
        }

    def shuffle_returns(
        self,
        returns: np.ndarray,
        trading_days: int = 252,
    ) -> dict[str, Any]:
        """Shuffle returns to test if strategy edge is real.

        Returns distribution of Sharpe ratios under null hypothesis.
        """
        n = len(returns)
        if n < 10:
            return {"sharpe_distribution": [], "pvalue": 1.0}

        observed_sharpe = self._compute_sharpe(returns, trading_days)

        sharpe_distribution = []
        for _ in range(self.n_simulations):
            shuffled = self.rng.permutation(returns)
            sr = self._compute_sharpe(shuffled, trading_days)
            sharpe_distribution.append(sr)

        pvalue = float(np.mean(np.array(sharpe_distribution) >= observed_sharpe))

        return {
            "observed_sharpe": float(observed_sharpe),
            "sharpe_distribution": sharpe_distribution,
            "pvalue": pvalue,
            "mean_shuffled": float(np.mean(sharpe_distribution)),
            "std_shuffled": float(np.std(sharpe_distribution)),
        }

    def block_bootstrap(
        self,
        returns: np.ndarray,
        block_size: int = 21,
        trading_days: int = 252,
    ) -> dict[str, Any]:
        """Block bootstrap preserving autocorrelation structure.

        Uses circular block bootstrap for more realistic simulations.
        """
        n = len(returns)
        if n < block_size * 2:
            return {"sharpe_distribution": [], "ci_sharpe_5": 0.0, "ci_sharpe_95": 0.0}

        n_blocks = n // block_size
        sharpe_distribution = []

        for _ in range(self.n_simulations):
            # Sample random block start positions
            starts = self.rng.integers(0, n, size=n_blocks)
            blocks = []
            for s in starts:
                block = np.take(returns, range(s, s + block_size), mode='wrap')
                blocks.append(block)

            sim_returns = np.concatenate(blocks)[:n]
            sr = self._compute_sharpe(sim_returns, trading_days)
            sharpe_distribution.append(sr)

        return {
            "sharpe_distribution": sharpe_distribution,
            "ci_sharpe_5": float(np.percentile(sharpe_distribution, 5)),
            "ci_sharpe_50": float(np.percentile(sharpe_distribution, 50)),
            "ci_sharpe_95": float(np.percentile(sharpe_distribution, 95)),
            "mean_sharpe": float(np.mean(sharpe_distribution)),
        }

    def stress_test(
        self,
        returns: np.ndarray,
        stress_scenarios: Optional[list[dict[str, Any]]] = None,
    ) -> list[dict[str, Any]]:
        """Apply stress scenarios to returns.

        Each scenario modifies returns (e.g., doubling volatility, adding drawdown).
        """
        if stress_scenarios is None:
            stress_scenarios = [
                {"name": "2x Volatility", "vol_multiplier": 2.0},
                {"name": "3x Volatility", "vol_multiplier": 3.0},
                {"name": "50% Worse Returns", "return_shift": -0.5},
                {"name": "Doubled Losses", "loss_multiplier": 2.0},
                {"name": "Correlated Crash", "crash_magnitude": -0.20, "crash_duration": 21},
            ]

        results = []
        for scenario in stress_scenarios:
            stressed = self._apply_stress(returns.copy(), scenario)
            metrics = self._quick_metrics(stressed)
            results.append({
                "scenario": scenario.get("name", "unknown"),
                **metrics,
            })

        return results

    def _apply_stress(self, returns: np.ndarray, scenario: dict[str, Any]) -> np.ndarray:
        """Apply a stress scenario to returns."""
        if "vol_multiplier" in scenario:
            mean_ret = np.mean(returns)
            returns = mean_ret + (returns - mean_ret) * scenario["vol_multiplier"]

        if "return_shift" in scenario:
            returns = returns * (1 + scenario["return_shift"])

        if "loss_multiplier" in scenario:
            mask = returns < 0
            returns[mask] *= scenario["loss_multiplier"]

        if "crash_magnitude" in scenario:
            mag = scenario["crash_magnitude"]
            duration = scenario.get("crash_duration", 21)
            start = self.rng.integers(0, max(len(returns) - duration, 1))
            daily_crash = (1 + mag) ** (1 / duration) - 1
            returns[start:start + duration] = daily_crash

        return returns

    def _compute_sharpe(self, returns: np.ndarray, trading_days: int = 252) -> float:
        """Compute annualized Sharpe ratio."""
        if len(returns) < 2:
            return 0.0
        mean_ret = np.mean(returns)
        std_ret = np.std(returns, ddof=1)
        return float(mean_ret / std_ret * np.sqrt(trading_days)) if std_ret > 0 else 0.0

    def _quick_metrics(self, returns: np.ndarray) -> dict[str, float]:
        """Compute quick summary metrics for a return series."""
        equity = np.cumprod(1 + returns) * 1_000_000
        peak = np.maximum.accumulate(equity)
        drawdown = (equity - peak) / np.where(peak > 0, peak, 1)

        return {
            "total_return": float(equity[-1] / equity[0] - 1) if len(equity) > 0 else 0.0,
            "sharpe_ratio": self._compute_sharpe(returns),
            "max_drawdown": float(np.min(drawdown)) if len(drawdown) > 0 else 0.0,
            "volatility": float(np.std(returns, ddof=1) * np.sqrt(252)) if len(returns) > 1 else 0.0,
        }
