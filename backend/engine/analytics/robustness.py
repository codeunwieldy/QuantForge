"""Anti-overfitting robustness suite: DSR, PBO, CPCV, Monte Carlo, Walk-Forward."""

from itertools import combinations
from typing import Any, Optional

import numpy as np
from scipy import stats


def deflated_sharpe_ratio(
    sharpe: float,
    n_trials: int,
    n_observations: int,
    skewness: float = 0.0,
    kurtosis: float = 3.0,
) -> dict[str, float]:
    """Compute the Deflated Sharpe Ratio (DSR).

    Adjusts the Sharpe ratio for the number of trials (strategies tested)
    and non-normality of returns. Based on Bailey & Lopez de Prado (2014).

    Args:
        sharpe: Observed Sharpe ratio.
        n_trials: Number of strategies/parameter combos tried.
        n_observations: Number of return observations.
        skewness: Skewness of returns.
        kurtosis: Kurtosis of returns (excess kurtosis + 3).

    Returns:
        Dict with 'dsr' and 'pvalue'.
    """
    if n_observations <= 1 or n_trials <= 0:
        return {"dsr": 0.0, "pvalue": 1.0}

    # Expected max Sharpe under null hypothesis of no skill
    euler_mascheroni = 0.5772156649
    expected_max_sr = np.sqrt(2 * np.log(n_trials)) - (
        (np.log(np.pi) + euler_mascheroni) / (2 * np.sqrt(2 * np.log(n_trials)))
    ) if n_trials > 1 else 0.0

    # Sharpe ratio standard error with non-normality correction
    sr_std = np.sqrt(
        (1 - skewness * sharpe + ((kurtosis - 1) / 4) * sharpe ** 2) / n_observations
    )

    if sr_std <= 0:
        return {"dsr": 0.0, "pvalue": 1.0}

    # DSR test statistic
    dsr_stat = (sharpe - expected_max_sr) / sr_std
    pvalue = float(1 - stats.norm.cdf(dsr_stat))

    return {
        "dsr": float(dsr_stat),
        "pvalue": pvalue,
    }


def probability_of_backtest_overfitting(
    returns_matrix: np.ndarray,
    n_splits: int = 10,
) -> dict[str, Any]:
    """Compute Probability of Backtest Overfitting (PBO) using CSCV.

    Combinatorial Symmetric Cross-Validation (CSCV) method.

    Args:
        returns_matrix: 2D array of (n_observations, n_strategies) returns.
        n_splits: Number of time-series splits for combinatorics.

    Returns:
        Dict with 'pbo' probability and 'logits' distribution.
    """
    if returns_matrix.ndim == 1:
        returns_matrix = returns_matrix.reshape(-1, 1)

    n_obs, n_strategies = returns_matrix.shape

    if n_obs < n_splits * 2 or n_strategies < 2:
        return {"pbo": 0.5, "logits": [0.0]}

    # Split into n_splits equal partitions
    split_size = n_obs // n_splits
    partitions = []
    for i in range(n_splits):
        start = i * split_size
        end = start + split_size
        partitions.append(returns_matrix[start:end])

    # Choose n_splits/2 partitions for in-sample, rest for out-of-sample
    half = n_splits // 2
    logits = []
    n_overfit = 0
    total_combos = 0

    for combo in combinations(range(n_splits), half):
        oos_indices = [i for i in range(n_splits) if i not in combo]

        # In-sample: combine selected partitions
        is_data = np.vstack([partitions[i] for i in combo])
        oos_data = np.vstack([partitions[i] for i in oos_indices])

        # Compute Sharpe for each strategy in-sample
        is_sharpe = np.mean(is_data, axis=0) / (np.std(is_data, axis=0, ddof=1) + 1e-10)
        best_is_idx = np.argmax(is_sharpe)

        # Check if best IS strategy is also best OOS
        oos_sharpe = np.mean(oos_data, axis=0) / (np.std(oos_data, axis=0, ddof=1) + 1e-10)

        # Compute relative rank of IS-best in OOS
        rank = np.sum(oos_sharpe <= oos_sharpe[best_is_idx]) / n_strategies

        # Logit of the rank
        rank_clipped = np.clip(rank, 0.01, 0.99)
        logit = np.log(rank_clipped / (1 - rank_clipped))
        logits.append(float(logit))

        if rank <= 0.5:
            n_overfit += 1
        total_combos += 1

    pbo = n_overfit / max(total_combos, 1)

    return {
        "pbo": float(pbo),
        "logits": logits,
    }


def monte_carlo_permutation(
    returns: np.ndarray,
    n_simulations: int = 1000,
    observed_sharpe: Optional[float] = None,
    trading_days: int = 252,
) -> dict[str, Any]:
    """Monte Carlo permutation test for strategy significance.

    Shuffles returns N times and computes the distribution of Sharpe ratios
    under the null hypothesis of no predictive power.

    Args:
        returns: Array of strategy returns.
        n_simulations: Number of random shuffles.
        observed_sharpe: Pre-computed Sharpe (computed if None).
        trading_days: Trading days for annualization.

    Returns:
        Dict with Sharpe distribution and p-value.
    """
    returns = np.array(returns, dtype=np.float64)
    returns = returns[np.isfinite(returns)]

    if len(returns) < 10:
        return {"sharpe_distribution": [], "pvalue": 1.0}

    if observed_sharpe is None:
        mean_ret = np.mean(returns)
        std_ret = np.std(returns, ddof=1)
        observed_sharpe = float(mean_ret / std_ret * np.sqrt(trading_days)) if std_ret > 0 else 0.0

    # Permutation test
    rng = np.random.default_rng(42)
    shuffled_sharpes = []

    for _ in range(n_simulations):
        shuffled = rng.permutation(returns)
        mean_s = np.mean(shuffled)
        std_s = np.std(shuffled, ddof=1)
        sr = float(mean_s / std_s * np.sqrt(trading_days)) if std_s > 0 else 0.0
        shuffled_sharpes.append(sr)

    # P-value: fraction of shuffled Sharpes >= observed
    pvalue = float(np.mean(np.array(shuffled_sharpes) >= observed_sharpe))

    return {
        "sharpe_distribution": shuffled_sharpes,
        "pvalue": pvalue,
        "observed_sharpe": float(observed_sharpe),
    }


def monte_carlo_bootstrap(
    returns: np.ndarray,
    n_simulations: int = 500,
    initial_capital: float = 1_000_000.0,
    block_size: int = 21,
    trading_days: int = 252,
    n_sample_paths: int = 24,
) -> dict[str, Any]:
    """Bootstrap return paths to estimate a plausible outcome distribution.

    Uses circular block bootstrap so the simulated paths preserve short-horizon
    serial dependence better than a pure shuffle. This is more useful for UI
    visualization and robustness diagnostics than a full-sample return
    permutation, which leaves Sharpe unchanged.
    """
    returns = np.array(returns, dtype=np.float64)
    returns = returns[np.isfinite(returns)]

    if len(returns) < 10:
        return {
            "observed_sharpe": 0.0,
            "sharpe_distribution": [],
            "probability_negative_sharpe": 1.0,
            "probability_terminal_loss": 1.0,
            "equity_ci_5": [],
            "equity_ci_50": [],
            "equity_ci_95": [],
            "terminal_value_ci_5": 0.0,
            "terminal_value_ci_50": 0.0,
            "terminal_value_ci_95": 0.0,
            "sample_paths": [],
            "terminal_values": [],
        }

    n = len(returns)
    block_size = max(1, min(block_size, n))
    observed_sharpe = _sharpe(returns, trading_days)
    rng = np.random.default_rng(42)

    all_curves = np.zeros((n_simulations, n + 1))
    all_curves[:, 0] = initial_capital
    simulated_sharpes = np.zeros(n_simulations)

    for idx in range(n_simulations):
        simulated_returns = _block_bootstrap_sample(returns, block_size, rng)
        simulated_sharpes[idx] = _sharpe(simulated_returns, trading_days)
        all_curves[idx, 1:] = initial_capital * np.cumprod(1 + simulated_returns)

    terminal_values = all_curves[:, -1]
    sample_indices = np.linspace(
        0,
        n_simulations - 1,
        num=min(n_sample_paths, n_simulations),
        dtype=int,
    )
    sample_paths = all_curves[sample_indices].tolist()

    return {
        "observed_sharpe": float(observed_sharpe),
        "sharpe_distribution": simulated_sharpes.tolist(),
        "probability_negative_sharpe": float(np.mean(simulated_sharpes <= 0)),
        "probability_terminal_loss": float(np.mean(terminal_values <= initial_capital)),
        "equity_ci_5": np.percentile(all_curves, 5, axis=0).tolist(),
        "equity_ci_50": np.percentile(all_curves, 50, axis=0).tolist(),
        "equity_ci_95": np.percentile(all_curves, 95, axis=0).tolist(),
        "terminal_value_ci_5": float(np.percentile(terminal_values, 5)),
        "terminal_value_ci_50": float(np.percentile(terminal_values, 50)),
        "terminal_value_ci_95": float(np.percentile(terminal_values, 95)),
        "sample_paths": sample_paths,
        "terminal_values": terminal_values.tolist(),
    }


def walk_forward_analysis(
    returns: np.ndarray,
    n_splits: int = 5,
    is_ratio: float = 0.7,
    trading_days: int = 252,
) -> dict[str, Any]:
    """Walk-forward analysis: rolling in-sample/out-of-sample comparison.

    Args:
        returns: Array of returns.
        n_splits: Number of walk-forward windows.
        is_ratio: Fraction of each window used for in-sample.
        trading_days: Trading days for annualization.

    Returns:
        Dict with per-split IS/OOS Sharpe ratios.
    """
    returns = np.array(returns, dtype=np.float64)
    n = len(returns)

    if n < n_splits * 10:
        return {"results": [], "oos_sharpe": 0.0}

    window_size = n // n_splits
    is_size = int(window_size * is_ratio)
    oos_size = window_size - is_size

    results = []
    oos_sharpes = []

    for i in range(n_splits):
        start = i * window_size
        is_end = start + is_size
        oos_end = start + window_size

        if oos_end > n:
            break

        is_returns = returns[start:is_end]
        oos_returns = returns[is_end:oos_end]

        is_sharpe = _sharpe(is_returns, trading_days)
        oos_sharpe = _sharpe(oos_returns, trading_days)
        oos_sharpes.append(oos_sharpe)

        results.append({
            "split": i + 1,
            "is_start": start,
            "is_end": int(is_end),
            "oos_start": int(is_end),
            "oos_end": int(oos_end),
            "is_sharpe": is_sharpe,
            "oos_sharpe": oos_sharpe,
            "degradation": is_sharpe - oos_sharpe,
        })

    avg_oos = float(np.mean(oos_sharpes)) if oos_sharpes else 0.0

    return {
        "results": results,
        "oos_sharpe": avg_oos,
    }


def parameter_sensitivity(
    param_grid_results: list[dict[str, Any]],
    metric_key: str = "sharpe_ratio",
) -> dict[str, Any]:
    """Analyze parameter sensitivity from a grid search.

    Args:
        param_grid_results: List of dicts with 'params' and metrics.
        metric_key: Which metric to analyze sensitivity for.

    Returns:
        Sensitivity analysis results.
    """
    if not param_grid_results:
        return {"sensitivity": {}, "best_params": {}, "stability_score": 0.0}

    # Extract metric values
    metrics = [r.get(metric_key, 0.0) for r in param_grid_results]
    metrics = np.array(metrics, dtype=np.float64)

    # Find best
    best_idx = np.argmax(metrics)
    best_params = param_grid_results[best_idx].get("params", {})
    best_value = float(metrics[best_idx])

    # Compute sensitivity per parameter
    all_params = set()
    for r in param_grid_results:
        all_params.update(r.get("params", {}).keys())

    sensitivity = {}
    for param_name in all_params:
        param_values = [r.get("params", {}).get(param_name) for r in param_grid_results]
        unique_values = sorted(set(v for v in param_values if v is not None))

        if len(unique_values) < 2:
            continue

        avg_by_value = {}
        for val in unique_values:
            mask = [pv == val for pv in param_values]
            avg_metric = float(np.mean(metrics[mask]))
            avg_by_value[str(val)] = avg_metric

        # Sensitivity = range of metric across parameter values / best metric
        range_val = max(avg_by_value.values()) - min(avg_by_value.values())
        sensitivity[param_name] = {
            "range": range_val,
            "values": avg_by_value,
            "normalized_sensitivity": range_val / max(abs(best_value), 1e-10),
        }

    # Stability score: fraction of parameter combinations within 80% of best
    threshold = best_value * 0.8 if best_value > 0 else best_value * 1.2
    if best_value > 0:
        stable = np.sum(metrics >= threshold)
    else:
        stable = np.sum(metrics <= threshold)
    stability_score = float(stable / len(metrics))

    return {
        "sensitivity": sensitivity,
        "best_params": best_params,
        "best_value": best_value,
        "stability_score": stability_score,
    }


def _sharpe(returns: np.ndarray, trading_days: int = 252) -> float:
    """Compute annualized Sharpe ratio."""
    if len(returns) < 2:
        return 0.0
    mean_ret = np.mean(returns)
    std_ret = np.std(returns, ddof=1)
    return float(mean_ret / std_ret * np.sqrt(trading_days)) if std_ret > 0 else 0.0


def _block_bootstrap_sample(
    returns: np.ndarray,
    block_size: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Sample one return path using circular block bootstrap."""
    n = len(returns)
    blocks: list[np.ndarray] = []

    while sum(len(block) for block in blocks) < n:
        start = int(rng.integers(0, n))
        block = np.take(returns, range(start, start + block_size), mode="wrap")
        blocks.append(block)

    return np.concatenate(blocks)[:n]
