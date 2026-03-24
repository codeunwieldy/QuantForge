"""Walk-forward optimization."""

from typing import Any, Callable, Optional

import numpy as np
import polars as pl

from engine.analytics.performance import compute_performance_metrics
from engine.strategy.compiler import StrategyCompiler
from engine.types import BacktestConfig


class WalkForwardOptimizer:
    """Walk-forward analysis with rolling in-sample/out-of-sample windows."""

    def __init__(
        self,
        source_code: str,
        source_type: str,
        config: BacktestConfig,
        data: pl.DataFrame,
        n_splits: int = 5,
        is_ratio: float = 0.7,
        param_grid: Optional[dict[str, list[Any]]] = None,
        engine_type: str = "vectorized",
    ):
        self.source_code = source_code
        self.source_type = source_type
        self.config = config
        self.data = data
        self.n_splits = n_splits
        self.is_ratio = is_ratio
        self.param_grid = param_grid or {}
        self.engine_type = engine_type
        self.compiler = StrategyCompiler()
        self._progress_callback: Optional[Callable[[float, str], None]] = None

    def set_progress_callback(self, callback: Callable[[float, str], None]) -> None:
        self._progress_callback = callback

    def run(self) -> dict[str, Any]:
        """Run walk-forward optimization.

        Returns results with in-sample and out-of-sample performance per window.
        """
        dates = sorted(self.data["date"].unique().to_list())
        n_dates = len(dates)

        if n_dates < self.n_splits * 10:
            return {"error": "Insufficient data for walk-forward analysis", "results": []}

        window_size = n_dates // self.n_splits
        is_size = int(window_size * self.is_ratio)

        results = []
        oos_sharpes = []
        total_steps = self.n_splits
        if self.param_grid:
            import itertools
            param_names = list(self.param_grid.keys())
            param_combos = list(itertools.product(*self.param_grid.values()))
            total_steps = self.n_splits * len(param_combos)

        step = 0

        for split in range(self.n_splits):
            start_idx = split * window_size
            is_end_idx = start_idx + is_size
            oos_end_idx = start_idx + window_size

            if oos_end_idx > n_dates:
                break

            is_dates = dates[start_idx:is_end_idx]
            oos_dates = dates[is_end_idx:oos_end_idx]

            is_data = self.data.filter(
                (pl.col("date") >= is_dates[0]) & (pl.col("date") <= is_dates[-1])
            )
            oos_data = self.data.filter(
                (pl.col("date") >= oos_dates[0]) & (pl.col("date") <= oos_dates[-1])
            )

            if self.param_grid:
                # Find best params in-sample
                best_is_sharpe = float("-inf")
                best_params = {}
                import itertools
                param_names = list(self.param_grid.keys())

                for combo in itertools.product(*self.param_grid.values()):
                    params = dict(zip(param_names, combo))
                    is_result = self._run_single(is_data, params)
                    sharpe = is_result.get("sharpe_ratio", float("-inf"))

                    if sharpe > best_is_sharpe:
                        best_is_sharpe = sharpe
                        best_params = params

                    step += 1
                    if self._progress_callback:
                        self._progress_callback(step / total_steps, f"Split {split+1}, params search")

                # Run OOS with best IS params
                is_metrics = self._run_single(is_data, best_params)
                oos_metrics = self._run_single(oos_data, best_params)
            else:
                # No param grid, just compile and run
                is_metrics = self._run_single(is_data, {})
                oos_metrics = self._run_single(oos_data, {})
                best_params = {}
                best_is_sharpe = is_metrics.get("sharpe_ratio", 0.0)

                step += 1
                if self._progress_callback:
                    self._progress_callback(step / total_steps, f"Split {split+1}/{self.n_splits}")

            oos_sharpe = oos_metrics.get("sharpe_ratio", 0.0)
            oos_sharpes.append(oos_sharpe)

            results.append({
                "split": split + 1,
                "is_start": str(is_dates[0]),
                "is_end": str(is_dates[-1]),
                "oos_start": str(oos_dates[0]),
                "oos_end": str(oos_dates[-1]),
                "best_params": best_params,
                "is_sharpe": is_metrics.get("sharpe_ratio", 0.0),
                "is_return": is_metrics.get("total_return", 0.0),
                "oos_sharpe": oos_sharpe,
                "oos_return": oos_metrics.get("total_return", 0.0),
                "degradation": is_metrics.get("sharpe_ratio", 0.0) - oos_sharpe,
            })

        avg_oos_sharpe = float(np.mean(oos_sharpes)) if oos_sharpes else 0.0

        return {
            "results": results,
            "avg_oos_sharpe": avg_oos_sharpe,
            "n_splits": self.n_splits,
            "is_ratio": self.is_ratio,
        }

    def _run_single(self, data: pl.DataFrame, params: dict[str, Any]) -> dict[str, Any]:
        """Run a single backtest with given parameters."""
        compile_result = self.compiler.compile(self.source_code, self.source_type, params=params)

        if not compile_result.success or compile_result.strategy is None:
            return {"sharpe_ratio": 0.0, "total_return": 0.0, "error": "Compilation failed"}

        from engine.simulation.vectorized import VectorizedEngine
        engine = VectorizedEngine(self.config, compile_result.strategy, backtest_id="wf_temp")

        try:
            result = engine.run(data)
            trade_dicts = [{"pnl": t.pnl} for t in result.trades]
            metrics = compute_performance_metrics(result.equity_curve, trade_dicts)
            return metrics
        except Exception as e:
            return {"sharpe_ratio": 0.0, "total_return": 0.0, "error": str(e)}
