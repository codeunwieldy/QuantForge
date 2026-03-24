"""Factor analytics: IC, quantile returns, turnover, factor decay."""

from typing import Any

import numpy as np
from scipy import stats


def compute_factor_analytics(
    signal_values: np.ndarray,
    forward_returns: np.ndarray,
    dates: list[Any],
    n_quantiles: int = 5,
    decay_horizons: list[int] | None = None,
) -> dict[str, Any]:
    """Compute factor analytics from signal values and forward returns.

    Args:
        signal_values: 2D array (dates x symbols) of signal values.
        forward_returns: 2D array (dates x symbols) of forward returns.
        dates: List of date labels.
        n_quantiles: Number of quantile buckets.
        decay_horizons: Horizons for factor decay analysis.

    Returns:
        Dictionary of factor analytics.
    """
    if decay_horizons is None:
        decay_horizons = [1, 5, 10, 21, 63]

    if signal_values.size == 0 or forward_returns.size == 0:
        return _empty_factor_analytics()

    n_dates = min(signal_values.shape[0], forward_returns.shape[0])
    signal_values = signal_values[:n_dates]
    forward_returns = forward_returns[:n_dates]
    valid_counts = [
        int(np.sum(np.isfinite(signal_values[t]) & np.isfinite(forward_returns[t])))
        for t in range(n_dates)
    ]
    effective_quantiles = _select_effective_quantiles(valid_counts, n_quantiles)

    # Information Coefficient (Spearman rank correlation per date)
    ic_series = []
    for t in range(n_dates):
        signals_t = signal_values[t]
        returns_t = forward_returns[t]
        ic_series.append(_compute_cross_sectional_ic(signals_t, returns_t))

    ic_array = np.array(ic_series)
    ic_mean = float(np.mean(ic_array))
    ic_std = float(np.std(ic_array, ddof=1)) if len(ic_array) > 1 else 0.0
    icir = ic_mean / ic_std if ic_std > 1e-10 else 0.0
    ic_hit_rate = float(np.mean(ic_array > 0)) if len(ic_array) > 0 else 0.0

    # Quantile return analysis
    quantile_returns = _compute_quantile_returns(signal_values, forward_returns, effective_quantiles)
    quantile_spread = 0.0
    if len(quantile_returns) >= 2:
        quantile_spread = float(quantile_returns[-1]["avg_return"] - quantile_returns[0]["avg_return"])

    # Turnover
    turnover_rate = _compute_turnover(signal_values)

    # Factor decay
    factor_decay = []
    for horizon in decay_horizons:
        if horizon < n_dates:
            shifted_returns = np.roll(forward_returns, -horizon, axis=0)[:n_dates - horizon]
            shifted_signals = signal_values[:n_dates - horizon]
            ic_at_horizon = []
            for t in range(len(shifted_signals)):
                ic_at_horizon.append(_compute_cross_sectional_ic(shifted_signals[t], shifted_returns[t]))
            avg_ic = float(np.mean(ic_at_horizon)) if ic_at_horizon else 0.0
            factor_decay.append({"horizon": horizon, "ic": avg_ic})

    # Cumulative factor return
    cum_factor_return = _compute_cumulative_factor_return(signal_values, forward_returns, dates[:n_dates])

    # IC time series for charting
    ic_chart_data = []
    for i, ic_val in enumerate(ic_series):
        label = str(dates[i]) if i < len(dates) else str(i)
        ic_chart_data.append({"date": label, "ic": ic_val})

    return {
        "ic_mean": ic_mean,
        "ic_std": ic_std,
        "icir": icir,
        "ic_hit_rate": ic_hit_rate,
        "ic_series": ic_chart_data,
        "quantile_returns": quantile_returns,
        "quantile_spread": quantile_spread,
        "turnover_rate": turnover_rate,
        "factor_decay": factor_decay,
        "cumulative_factor_return": cum_factor_return,
        "cross_sectional_breadth": float(np.median(valid_counts)) if valid_counts else 0.0,
        "effective_quantiles": effective_quantiles,
    }


def _compute_quantile_returns(
    signals: np.ndarray, returns: np.ndarray, n_quantiles: int
) -> list[dict[str, Any]]:
    """Compute average cross-sectional returns per quantile bucket."""
    if signals.size == 0 or returns.size == 0 or n_quantiles < 2:
        return []

    bucket_returns: dict[int, list[float]] = {bucket: [] for bucket in range(n_quantiles)}

    for t in range(signals.shape[0]):
        valid = np.isfinite(signals[t]) & np.isfinite(returns[t])
        if valid.sum() < 2:
            continue

        signals_t = signals[t][valid]
        returns_t = returns[t][valid]
        ranks = stats.rankdata(signals_t, method="ordinal") - 1
        scaled = np.floor(ranks * n_quantiles / max(len(signals_t), 1)).astype(int)
        bucket_indices = np.clip(scaled, 0, n_quantiles - 1)

        for bucket in range(n_quantiles):
            bucket_mask = bucket_indices == bucket
            if np.any(bucket_mask):
                bucket_returns[bucket].append(float(np.mean(returns_t[bucket_mask])))

    results = []
    for bucket in range(n_quantiles):
        samples = bucket_returns[bucket]
        if samples:
            results.append(
                {
                    "quantile": bucket + 1,
                    "avg_return": float(np.mean(samples)),
                    "count": len(samples),
                }
            )

    return results


def _compute_turnover(signals: np.ndarray) -> float:
    """Compute average signal turnover rate."""
    if signals.shape[0] < 2:
        return 0.0

    turnovers = []
    for t in range(1, signals.shape[0]):
        prev = signals[t - 1]
        curr = signals[t]
        valid = np.isfinite(prev) & np.isfinite(curr)
        if valid.sum() > 0:
            # Turnover as fraction of positions that changed
            changes = np.abs(np.sign(curr[valid]) - np.sign(prev[valid]))
            turnover = float(np.mean(changes > 0))
            turnovers.append(turnover)

    return float(np.mean(turnovers)) if turnovers else 0.0


def _compute_cumulative_factor_return(
    signals: np.ndarray, returns: np.ndarray, dates: list[Any]
) -> list[dict[str, Any]]:
    """Compute cumulative long-short factor return."""
    cum_return = 1.0
    results = []

    for t in range(signals.shape[0]):
        valid = np.isfinite(signals[t]) & np.isfinite(returns[t])
        if valid.sum() >= 2:
            sig = signals[t][valid]
            ret = returns[t][valid]

            ranks = stats.rankdata(sig, method="ordinal")
            long_mask = ranks >= np.percentile(ranks, 80)
            short_mask = ranks <= np.percentile(ranks, 20)

            long_ret = float(np.mean(ret[long_mask])) if long_mask.sum() > 0 else 0.0
            short_ret = float(np.mean(ret[short_mask])) if short_mask.sum() > 0 else 0.0

            period_return = long_ret - short_ret
            cum_return *= (1 + period_return)

        label = str(dates[t]) if t < len(dates) else str(t)
        results.append({"date": label, "cumulative_return": cum_return - 1})

    return results


def _empty_factor_analytics() -> dict[str, Any]:
    return {
        "ic_mean": 0.0, "ic_std": 0.0, "icir": 0.0,
        "ic_hit_rate": 0.0,
        "ic_series": [], "quantile_returns": [],
        "quantile_spread": 0.0,
        "turnover_rate": 0.0, "factor_decay": [],
        "cumulative_factor_return": [],
        "cross_sectional_breadth": 0.0,
        "effective_quantiles": 0,
    }


def _select_effective_quantiles(valid_counts: list[int], requested_quantiles: int) -> int:
    """Choose a quantile count that matches the typical cross-sectional breadth."""
    positive_counts = [count for count in valid_counts if count >= 2]
    if not positive_counts:
        return 0

    median_count = int(np.median(positive_counts))
    return max(2, min(requested_quantiles, median_count))


def _compute_cross_sectional_ic(signals_t: np.ndarray, returns_t: np.ndarray) -> float:
    """Compute a stable IC for one cross-section, even for small universes."""
    valid = np.isfinite(signals_t) & np.isfinite(returns_t)
    if valid.sum() < 2:
        return 0.0

    signal_slice = np.asarray(signals_t[valid], dtype=np.float64)
    return_slice = np.asarray(returns_t[valid], dtype=np.float64)

    if np.unique(signal_slice).size < 2 or np.unique(return_slice).size < 2:
        return 0.0

    corr, _ = stats.spearmanr(signal_slice, return_slice)
    if np.isfinite(corr):
        return float(corr)

    corr = np.corrcoef(signal_slice, return_slice)[0, 1]
    return float(corr) if np.isfinite(corr) else 0.0
