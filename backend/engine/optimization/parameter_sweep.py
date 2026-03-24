"""Parameter sweep (grid search) for strategy optimization."""

import itertools
from typing import Any, Callable, Optional

import numpy as np
import polars as pl

from engine.analytics.performance import compute_performance_metrics
from engine.simulation.base import BacktestResult
from engine.strategy.compiler import StrategyCompiler
from engine.types import BacktestConfig


class ParameterSweep:
    """Performs grid search over strategy parameters."""

    def __init__(
        self,
        source_code: str,
        source_type: str,
        param_grid: dict[str, list[Any]],
        config: BacktestConfig,
        data: pl.DataFrame,
        engine_type: str = "vectorized",
    ):
        self.source_code = source_code
        self.source_type = source_type
        self.param_grid = param_grid
        self.config = config
        self.data = data
        self.engine_type = engine_type
        self.compiler = StrategyCompiler()
        self._progress_callback: Optional[Callable[[float, str], None]] = None

    def set_progress_callback(self, callback: Callable[[float, str], None]) -> None:
        self._progress_callback = callback

    def run(self) -> list[dict[str, Any]]:
        """Run the parameter sweep.

        Returns a list of results, one per parameter combination.
        """
        # Generate all combinations
        param_names = list(self.param_grid.keys())
        param_values = list(self.param_grid.values())
        combinations = list(itertools.product(*param_values))
        total = len(combinations)
        results = []

        for i, combo in enumerate(combinations):
            params = dict(zip(param_names, combo))

            # Compile strategy with these params
            compile_result = self.compiler.compile(
                self.source_code, self.source_type, params=params
            )

            if not compile_result.success or compile_result.strategy is None:
                results.append({
                    "params": params,
                    "error": compile_result.errors[0] if compile_result.errors else "Compilation failed",
                })
                continue

            # Run backtest
            from engine.simulation.vectorized import VectorizedEngine
            from engine.simulation.event_driven import EventDrivenEngine

            if self.engine_type == "event_driven":
                engine = EventDrivenEngine(self.config, compile_result.strategy, backtest_id=f"sweep_{i}")
            else:
                engine = VectorizedEngine(self.config, compile_result.strategy, backtest_id=f"sweep_{i}")

            try:
                bt_result = engine.run(self.data)

                # Compute metrics
                trade_dicts = [
                    {"pnl": t.pnl, "pnl_pct": t.pnl_pct, "slippage": t.slippage,
                     "commission": t.commission, "entry_price": t.entry_price,
                     "quantity": t.quantity, "symbol": t.symbol}
                    for t in bt_result.trades
                ]
                metrics = compute_performance_metrics(bt_result.equity_curve, trade_dicts)

                results.append({
                    "params": params,
                    "sharpe_ratio": metrics.get("sharpe_ratio", 0.0),
                    "total_return": metrics.get("total_return", 0.0),
                    "max_drawdown": metrics.get("max_drawdown", 0.0),
                    "win_rate": metrics.get("win_rate", 0.0),
                    "total_trades": metrics.get("total_trades", 0),
                    "cagr": metrics.get("cagr", 0.0),
                    "sortino_ratio": metrics.get("sortino_ratio", 0.0),
                    "calmar_ratio": metrics.get("calmar_ratio", 0.0),
                    "all_metrics": metrics,
                })

            except Exception as e:
                results.append({
                    "params": params,
                    "error": str(e),
                })

            if self._progress_callback:
                self._progress_callback((i + 1) / total, f"Sweep {i + 1}/{total}")

        return results

    def get_best(
        self,
        results: list[dict[str, Any]],
        metric: str = "sharpe_ratio",
    ) -> Optional[dict[str, Any]]:
        """Get the best parameter combination by a given metric."""
        valid = [r for r in results if "error" not in r]
        if not valid:
            return None
        return max(valid, key=lambda r: r.get(metric, float("-inf")))

    def get_heatmap(
        self,
        results: list[dict[str, Any]],
        x_param: str,
        y_param: str,
        metric: str = "sharpe_ratio",
    ) -> dict[str, Any]:
        """Generate heatmap data for two parameters."""
        x_values = sorted(set(r["params"].get(x_param) for r in results if "params" in r))
        y_values = sorted(set(r["params"].get(y_param) for r in results if "params" in r))

        grid = np.full((len(y_values), len(x_values)), np.nan)

        for r in results:
            if "error" in r:
                continue
            x_val = r["params"].get(x_param)
            y_val = r["params"].get(y_param)
            if x_val in x_values and y_val in y_values:
                xi = x_values.index(x_val)
                yi = y_values.index(y_val)
                grid[yi, xi] = r.get(metric, 0.0)

        return {
            "x_param": x_param,
            "y_param": y_param,
            "x_values": [str(v) for v in x_values],
            "y_values": [str(v) for v in y_values],
            "grid": grid.tolist(),
            "metric": metric,
        }
