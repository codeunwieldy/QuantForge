"""Analytics service for computing and retrieving analytics data."""

import math
from typing import Any

import numpy as np

from app.core.exceptions import NotFoundError
from app.infrastructure.storage import get_storage
from engine.analytics.execution import compute_execution_analytics
from engine.analytics.factor import compute_factor_analytics
from engine.analytics.performance import compute_periodic_returns
from engine.analytics.robustness import (
    deflated_sharpe_ratio,
    monte_carlo_bootstrap,
    probability_of_backtest_overfitting,
    walk_forward_analysis,
)
from engine.optimization.monte_carlo import MonteCarloSimulator


class AnalyticsService:
    """Service for computing analytics on backtest results."""

    def __init__(self):
        self.storage = get_storage()

    def get_tearsheet(self, backtest_id: str) -> dict[str, Any]:
        """Get the full tear sheet for a backtest."""
        try:
            return normalize_metrics_payload(self.storage.read_results_metrics(backtest_id))
        except Exception:
            raise NotFoundError(f"No metrics found for backtest {backtest_id}")

    def get_factor_analytics(self, backtest_id: str) -> dict[str, Any]:
        """Compute factor analytics for a backtest."""
        try:
            traces_df = self.storage.read_results_traces(backtest_id)
        except Exception:
            raise NotFoundError(f"No traces found for backtest {backtest_id}")

        # Extract signal values and forward returns
        if traces_df.is_empty():
            return {
                "ic_mean": 0.0, "ic_std": 0.0, "icir": 0.0,
                "ic_series": [], "quantile_returns": [],
                "turnover_rate": 0.0, "factor_decay": [],
                "cumulative_factor_return": [],
            }

        import polars as pl

        signal_traces = traces_df.filter(pl.col("signal_value").is_not_null())
        if signal_traces.is_empty():
            return {
                "ic_mean": 0.0, "ic_std": 0.0, "icir": 0.0,
                "ic_series": [], "quantile_returns": [],
                "quantile_spread": 0.0, "turnover_rate": 0.0,
                "factor_decay": [], "cumulative_factor_return": [],
                "cross_sectional_breadth": 0.0, "effective_quantiles": 0,
            }

        time_col = self._resolve_time_column(signal_traces)
        dates = sorted(signal_traces[time_col].unique().to_list())
        symbols = sorted(traces_df["symbol"].unique().to_list())

        n_dates = len(dates)
        n_symbols = len(symbols)

        signal_matrix = np.full((n_dates, n_symbols), np.nan, dtype=np.float64)
        return_matrix = np.full((n_dates, n_symbols), np.nan, dtype=np.float64)

        sym_to_idx = {s: i for i, s in enumerate(symbols)}
        date_to_idx = {d: i for i, d in enumerate(dates)}

        for row in signal_traces.iter_rows(named=True):
            d_idx = date_to_idx.get(row[time_col], -1)
            s_idx = sym_to_idx.get(row["symbol"], -1)
            signal_value = row.get("signal_value")
            if d_idx >= 0 and s_idx >= 0 and signal_value is not None:
                signal_matrix[d_idx, s_idx] = float(signal_value)

        # Compute forward returns from bar close prices
        for d_idx in range(n_dates - 1):
            for s_idx, symbol in enumerate(symbols):
                curr_rows = signal_traces.filter(
                    (pl.col(time_col) == dates[d_idx]) & (pl.col("symbol") == symbol)
                )
                next_rows = signal_traces.filter(
                    (pl.col(time_col) == dates[min(d_idx + 1, n_dates - 1)]) & (pl.col("symbol") == symbol)
                )
                if not curr_rows.is_empty() and not next_rows.is_empty():
                    curr_close = curr_rows["bar_close"][0]
                    next_close = next_rows["bar_close"][0]
                    if curr_close > 0:
                        return_matrix[d_idx, s_idx] = float((next_close / curr_close) - 1)

        return sanitize_json_payload(
            compute_factor_analytics(
            signal_values=signal_matrix,
            forward_returns=return_matrix,
            dates=dates,
            )
        )

    def get_execution_analytics(self, backtest_id: str) -> dict[str, Any]:
        """Get execution quality analytics."""
        try:
            metrics = self.storage.read_results_metrics(backtest_id)
        except Exception:
            raise NotFoundError(f"No metrics found for backtest {backtest_id}")

        exec_data = metrics.get("execution", {})
        if exec_data:
            return sanitize_json_payload(exec_data)

        # Fallback: compute from trades
        try:
            trades_df = self.storage.read_results_trades(backtest_id)
            trade_dicts = trades_df.to_dicts() if not trades_df.is_empty() else []
            return sanitize_json_payload(compute_execution_analytics(trade_dicts, []))
        except Exception:
            return sanitize_json_payload(compute_execution_analytics([], []))

    def get_robustness_analysis(
        self,
        backtest_id: str,
        n_trials: int = 1,
    ) -> dict[str, Any]:
        """Compute robustness analysis for a backtest."""
        try:
            metrics = self.storage.read_results_metrics(backtest_id)
            portfolio_df = self.storage.read_results_portfolio(backtest_id)
        except Exception:
            raise NotFoundError(f"No results found for backtest {backtest_id}")

        # Extract returns
        if portfolio_df.is_empty():
            return {
                "deflated_sharpe_ratio": 0.0, "dsr_pvalue": 1.0,
                "pbo_probability": 0.5, "pbo_logits": [],
                "monte_carlo_observed_sharpe": 0.0,
                "monte_carlo_sharpe_distribution": [], "monte_carlo_pvalue": 1.0,
                "monte_carlo_probability_negative_sharpe": 1.0,
                "monte_carlo_probability_terminal_loss": 1.0,
                "monte_carlo_terminal_value_ci_5": 0.0,
                "monte_carlo_terminal_value_ci_50": 0.0,
                "monte_carlo_terminal_value_ci_95": 0.0,
                "monte_carlo_equity_bands": [],
                "block_bootstrap_sharpe_distribution": [],
                "block_bootstrap_ci_5": 0.0,
                "block_bootstrap_ci_50": 0.0,
                "block_bootstrap_ci_95": 0.0,
                "walk_forward_results": [], "walk_forward_oos_sharpe": 0.0,
                "stress_test_results": [],
            }

        equities = portfolio_df["total_value"].to_numpy() if "total_value" in portfolio_df.columns else portfolio_df["equity"].to_numpy()
        returns = np.diff(equities) / equities[:-1]
        returns = returns[np.isfinite(returns)]

        sharpe = metrics.get("sharpe_ratio", 0.0)
        skewness = metrics.get("skewness", 0.0)
        kurtosis = metrics.get("kurtosis", 3.0) + 3  # Excess -> regular
        time_col = self._resolve_time_column(portfolio_df)
        dates = (
            self._serialize_dates(portfolio_df[time_col].to_list())
            if time_col in portfolio_df.columns
            else [str(index) for index in range(len(equities))]
        )

        # DSR
        dsr_result = deflated_sharpe_ratio(
            sharpe=sharpe,
            n_trials=max(n_trials, 1),
            n_observations=len(returns),
            skewness=skewness,
            kurtosis=kurtosis,
        )

        # PBO (using returns as a single strategy)
        returns_matrix = returns.reshape(-1, 1)
        pbo_result = probability_of_backtest_overfitting(returns_matrix, n_splits=8)

        # Monte Carlo
        mc_result = monte_carlo_bootstrap(
            returns,
            n_simulations=500,
            initial_capital=float(equities[0]),
        )
        simulator = MonteCarloSimulator(n_simulations=250, seed=42)
        block_bootstrap_result = simulator.block_bootstrap(returns, block_size=min(21, max(len(returns) // 5, 5)))
        stress_test_results = simulator.stress_test(returns)

        # Walk-Forward
        wf_result = walk_forward_analysis(returns, n_splits=5)

        return sanitize_json_payload({
            "deflated_sharpe_ratio": dsr_result["dsr"],
            "dsr_pvalue": dsr_result["pvalue"],
            "pbo_probability": pbo_result["pbo"],
            "pbo_logits": pbo_result["logits"],
            "monte_carlo_observed_sharpe": mc_result["observed_sharpe"],
            "monte_carlo_sharpe_distribution": mc_result["sharpe_distribution"],
            "monte_carlo_pvalue": mc_result["probability_negative_sharpe"],
            "monte_carlo_probability_negative_sharpe": mc_result["probability_negative_sharpe"],
            "monte_carlo_probability_terminal_loss": mc_result["probability_terminal_loss"],
            "monte_carlo_terminal_value_ci_5": mc_result["terminal_value_ci_5"],
            "monte_carlo_terminal_value_ci_50": mc_result["terminal_value_ci_50"],
            "monte_carlo_terminal_value_ci_95": mc_result["terminal_value_ci_95"],
            "monte_carlo_equity_bands": self._build_equity_band_series(
                dates=dates,
                equities=equities,
                ci_5=mc_result["equity_ci_5"],
                ci_50=mc_result["equity_ci_50"],
                ci_95=mc_result["equity_ci_95"],
            ),
            "monte_carlo_sample_paths": self._build_sample_path_series(
                dates=dates,
                paths=mc_result.get("sample_paths", []),
            ),
            "monte_carlo_terminal_values": mc_result.get("terminal_values", []),
            "block_bootstrap_sharpe_distribution": block_bootstrap_result.get("sharpe_distribution", []),
            "block_bootstrap_ci_5": block_bootstrap_result.get("ci_sharpe_5"),
            "block_bootstrap_ci_50": block_bootstrap_result.get("ci_sharpe_50"),
            "block_bootstrap_ci_95": block_bootstrap_result.get("ci_sharpe_95"),
            "walk_forward_results": wf_result["results"],
            "walk_forward_oos_sharpe": wf_result["oos_sharpe"],
            "stress_test_results": stress_test_results,
        })

    def get_intraday_research(self, backtest_id: str) -> dict[str, Any]:
        """Return intraday strategy research payload when available."""
        try:
            metrics = self.storage.read_results_metrics(backtest_id)
        except Exception:
            raise NotFoundError(f"No metrics found for backtest {backtest_id}")

        research = metrics.get("intraday_research")
        if research:
            return sanitize_json_payload(research)

        return sanitize_json_payload({
            "summary": {
                "candidate_count": 0,
                "selected_count": 0,
                "selection_rate": 0.0,
                "first_target_hit_rate": 0.0,
                "full_target_hit_rate": 0.0,
                "stop_rate": 0.0,
                "session_close_rate": 0.0,
                "expectancy_by_weekday": [],
                "expectancy_by_regime": [],
            },
            "candidate_days": [],
            "replay_events": [],
            "universe_bias_flags": {},
        })

    def _build_equity_band_series(
        self,
        dates: list[str],
        equities: np.ndarray,
        ci_5: list[float],
        ci_50: list[float],
        ci_95: list[float],
    ) -> list[dict[str, Any]]:
        """Align observed equity with simulated confidence bands for charting."""
        series_length = min(len(dates), len(equities), len(ci_5), len(ci_50), len(ci_95))
        return [
            {
                "date": dates[index],
                "observed_equity": float(equities[index]),
                "ci_5": float(ci_5[index]),
                "ci_50": float(ci_50[index]),
                "ci_95": float(ci_95[index]),
            }
            for index in range(series_length)
        ]

    def _build_sample_path_series(
        self,
        dates: list[str],
        paths: list[list[float]],
    ) -> list[dict[str, Any]]:
        """Align sampled Monte Carlo paths with chart dates."""
        if not dates or not paths:
            return []

        series_length = min(len(dates), *(len(path) for path in paths))
        aligned: list[dict[str, Any]] = []

        for index in range(series_length):
            row: dict[str, Any] = {"date": dates[index]}
            for path_index, path in enumerate(paths, start=1):
                row[f"path_{path_index}"] = float(path[index])
            aligned.append(row)

        return aligned

    def _serialize_dates(self, values: list[Any]) -> list[str]:
        """Normalize date-like values into API-safe strings."""
        return [str(value) for value in values]

    def _resolve_time_column(self, df) -> str:
        """Prefer timestamped axes for intraday outputs and fall back to session dates."""
        if "timestamp" in df.columns and df["timestamp"].null_count() < len(df):
            return "timestamp"
        return "date"


def normalize_metrics_payload(metrics: dict[str, Any]) -> dict[str, Any]:
    """Patch stored metrics into the shapes expected by the current UI."""
    normalized = dict(metrics)
    normalized["monthly_returns"] = [
        item
        for item in (
            _normalize_monthly_return(entry)
            for entry in metrics.get("monthly_returns", [])
        )
        if item is not None
    ]
    normalized["yearly_returns"] = [
        item
        for item in (
            _normalize_yearly_return(entry)
            for entry in metrics.get("yearly_returns", [])
        )
        if item is not None
    ]
    return sanitize_json_payload(normalized)


def recompute_period_metrics_from_equity_curve(
    metrics: dict[str, Any],
    equity_curve: list[dict[str, Any]],
) -> dict[str, Any]:
    """Rebuild monthly and yearly returns from the live equity curve."""
    normalized = normalize_metrics_payload(metrics)
    if not equity_curve:
        return normalized

    normalized["monthly_returns"] = compute_periodic_returns(equity_curve, "month")
    normalized["yearly_returns"] = compute_periodic_returns(equity_curve, "year")
    return sanitize_json_payload(normalized)


def _normalize_monthly_return(entry: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize legacy monthly period strings like '(2020, 1)' to YYYY-MM."""
    period = entry.get("period")
    period_str = _coerce_period_string(period)
    if period_str is None:
        return None
    return {"period": period_str, "return": float(entry.get("return", 0.0))}


def _normalize_yearly_return(entry: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize yearly return records into a stable integer year."""
    year = entry.get("year")
    if year is None and "period" in entry:
        period = _coerce_period_string(entry.get("period"))
        if period:
            year = int(period[:4])
    if year is None:
        return None
    return {"year": int(year), "return": float(entry.get("return", 0.0))}


def _coerce_period_string(value: Any) -> str | None:
    """Parse period strings from legacy metrics payloads."""
    if value is None:
        return None

    if isinstance(value, tuple) and len(value) >= 2:
        return f"{int(value[0]):04d}-{int(value[1]):02d}"

    text = str(value).strip()
    if len(text) >= 7 and text[4] == "-":
        return text[:7]

    if text.startswith("(") and text.endswith(")"):
        raw_year, raw_month = [part.strip() for part in text[1:-1].split(",", maxsplit=1)]
        return f"{int(raw_year):04d}-{int(raw_month):02d}"

    return None


def sanitize_json_payload(value: Any) -> Any:
    """Convert non-finite numeric payload values into JSON-safe representations."""
    if isinstance(value, dict):
        return {key: sanitize_json_payload(item) for key, item in value.items()}

    if isinstance(value, list):
        return [sanitize_json_payload(item) for item in value]

    if isinstance(value, tuple):
        return [sanitize_json_payload(item) for item in value]

    if isinstance(value, np.ndarray):
        return [sanitize_json_payload(item) for item in value.tolist()]

    if isinstance(value, np.generic):
        return sanitize_json_payload(value.item())

    if isinstance(value, float):
        return value if math.isfinite(value) else None

    return value
