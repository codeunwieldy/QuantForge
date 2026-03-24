"""Tear sheet generation combining all analytics."""

from typing import Any, Optional

import numpy as np

from engine.analytics.execution import compute_execution_analytics
from engine.analytics.performance import compute_performance_metrics


def generate_tearsheet(
    equity_curve: list[dict[str, Any]],
    trades: list[dict[str, Any]],
    risk_free_rate: float = 0.05,
    benchmark_returns: Optional[np.ndarray] = None,
) -> dict[str, Any]:
    """Generate a complete tear sheet combining performance and execution analytics.

    Args:
        equity_curve: List of equity curve data points.
        trades: List of trade records.
        risk_free_rate: Annual risk-free rate.
        benchmark_returns: Optional benchmark return series.

    Returns:
        Complete tear sheet dictionary.
    """
    # Performance metrics
    perf = compute_performance_metrics(
        equity_curve=equity_curve,
        trades=trades,
        risk_free_rate=risk_free_rate,
        benchmark_returns=benchmark_returns,
    )

    # Execution analytics
    exec_analytics = compute_execution_analytics(trades, equity_curve)

    # Compute drawdown series for charting
    drawdown_series = []
    if equity_curve:
        equities = [e["equity"] for e in equity_curve]
        peak = equities[0]
        for i, entry in enumerate(equity_curve):
            peak = max(peak, equities[i])
            dd = (equities[i] - peak) / peak if peak > 0 else 0.0
            drawdown_series.append({
                "date": entry["date"],
                "drawdown": float(dd),
            })

    # Return distribution for histogram
    return_distribution = []
    if len(equity_curve) > 1:
        equities = np.array([e["equity"] for e in equity_curve], dtype=np.float64)
        returns = np.diff(equities) / equities[:-1]
        returns = returns[np.isfinite(returns)]

        if len(returns) > 0:
            counts, bin_edges = np.histogram(returns, bins=50)
            for i in range(len(counts)):
                return_distribution.append({
                    "bin_start": float(bin_edges[i]),
                    "bin_end": float(bin_edges[i + 1]),
                    "count": int(counts[i]),
                })

    # Combine everything
    tearsheet = {
        **perf,
        "execution": exec_analytics,
        "drawdown_series": drawdown_series,
        "return_distribution": return_distribution,
    }

    return tearsheet
