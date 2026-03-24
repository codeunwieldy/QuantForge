"""Performance metrics computation."""

from datetime import date, datetime
from typing import Any, Optional

import numpy as np
from scipy import stats


def compute_performance_metrics(
    equity_curve: list[dict[str, Any]],
    trades: list[dict[str, Any]],
    risk_free_rate: float = 0.05,
    benchmark_returns: Optional[np.ndarray] = None,
    trading_days_per_year: int = 252,
) -> dict[str, Any]:
    """Compute comprehensive performance metrics.

    Args:
        equity_curve: List of dicts with 'date' and 'equity' keys.
        trades: List of trade dicts with PnL info.
        risk_free_rate: Annual risk-free rate for Sharpe calculation.
        benchmark_returns: Optional benchmark returns for relative metrics.
        trading_days_per_year: Trading days per year for annualization.

    Returns:
        Dictionary of all performance metrics.
    """
    if not equity_curve or len(equity_curve) < 2:
        return _empty_metrics()

    equities = np.array([e["equity"] for e in equity_curve], dtype=np.float64)
    returns = np.diff(equities) / equities[:-1]
    returns = np.nan_to_num(returns, nan=0.0, posinf=0.0, neginf=0.0)

    n_days = len(returns)
    if n_days == 0:
        return _empty_metrics()

    # Basic returns
    total_return = (equities[-1] / equities[0]) - 1
    years = n_days / trading_days_per_year
    cagr = (equities[-1] / equities[0]) ** (1 / max(years, 0.01)) - 1 if equities[0] > 0 else 0.0

    # Volatility
    ann_vol = np.std(returns, ddof=1) * np.sqrt(trading_days_per_year) if len(returns) > 1 else 0.0

    # Risk-free daily rate
    rf_daily = (1 + risk_free_rate) ** (1 / trading_days_per_year) - 1
    excess_returns = returns - rf_daily

    # Sharpe Ratio
    sharpe = (np.mean(excess_returns) / np.std(excess_returns, ddof=1) * np.sqrt(trading_days_per_year)
              if np.std(excess_returns) > 0 else 0.0)

    # Sortino Ratio
    downside_returns = returns[returns < 0]
    downside_std = np.std(downside_returns, ddof=1) if len(downside_returns) > 1 else 1e-10
    sortino = (np.mean(excess_returns) / downside_std * np.sqrt(trading_days_per_year)
               if downside_std > 0 else 0.0)

    # Drawdown
    peak = np.maximum.accumulate(equities)
    drawdowns = (equities - peak) / np.where(peak > 0, peak, 1)
    max_dd = float(np.min(drawdowns))
    avg_dd = float(np.mean(drawdowns[drawdowns < 0])) if np.any(drawdowns < 0) else 0.0

    # Max drawdown duration
    dd_duration, dd_recovery = _compute_drawdown_duration(equities)

    # Calmar Ratio
    calmar = cagr / abs(max_dd) if abs(max_dd) > 0 else 0.0

    # Trade statistics
    trade_pnls = [t.get("pnl", 0) for t in trades] if trades else []
    winning_trades = [p for p in trade_pnls if p > 0]
    losing_trades = [p for p in trade_pnls if p < 0]

    total_trades = len(trade_pnls)
    win_rate = len(winning_trades) / max(total_trades, 1)
    avg_win = float(np.mean(winning_trades)) if winning_trades else 0.0
    avg_loss = float(np.mean(losing_trades)) if losing_trades else 0.0
    profit_factor = sum(winning_trades) / abs(sum(losing_trades)) if losing_trades else float('inf')
    expectancy = float(np.mean(trade_pnls)) if trade_pnls else 0.0

    # Longest losing streak
    longest_streak = _longest_losing_streak(trade_pnls)

    # VaR and CVaR
    var_95 = float(np.percentile(returns, 5)) if len(returns) > 0 else 0.0
    var_99 = float(np.percentile(returns, 1)) if len(returns) > 0 else 0.0
    cvar_95 = float(np.mean(returns[returns <= var_95])) if np.any(returns <= var_95) else var_95

    # Distribution stats
    skew = float(stats.skew(returns)) if len(returns) > 2 else 0.0
    kurt = float(stats.kurtosis(returns)) if len(returns) > 3 else 0.0

    # Tail ratio
    upper_tail = np.abs(np.percentile(returns, 95))
    lower_tail = np.abs(np.percentile(returns, 5))
    tail_ratio = upper_tail / lower_tail if lower_tail > 0 else 0.0

    # Payoff ratio
    payoff_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else float('inf')

    # Benchmark-relative metrics
    beta = alpha = ir = tracking_error = None
    if benchmark_returns is not None and len(benchmark_returns) == len(returns):
        beta, alpha_daily, _, _, _ = stats.linregress(benchmark_returns, returns)
        alpha = float(alpha_daily * trading_days_per_year)
        active_returns = returns - benchmark_returns
        tracking_error = float(np.std(active_returns, ddof=1) * np.sqrt(trading_days_per_year))
        ir = float(np.mean(active_returns) / np.std(active_returns, ddof=1) * np.sqrt(trading_days_per_year)
                    if np.std(active_returns) > 0 else 0.0)
        beta = float(beta)

    # Monthly and yearly returns
    monthly_returns = compute_periodic_returns(equity_curve, "month")
    yearly_returns = compute_periodic_returns(equity_curve, "year")

    return {
        "total_return": float(total_return),
        "cagr": float(cagr),
        "annualized_volatility": float(ann_vol),
        "sharpe_ratio": float(sharpe),
        "sortino_ratio": float(sortino),
        "calmar_ratio": float(calmar),
        "max_drawdown": float(max_dd),
        "max_drawdown_duration_days": dd_duration,
        "max_drawdown_recovery_days": dd_recovery,
        "average_drawdown": float(avg_dd),
        "win_rate": float(win_rate),
        "avg_win": float(avg_win),
        "avg_loss": float(avg_loss),
        "profit_factor": float(min(profit_factor, 999.99)),
        "expectancy": float(expectancy),
        "longest_losing_streak": longest_streak,
        "beta": beta,
        "alpha": alpha,
        "information_ratio": ir,
        "tracking_error": tracking_error,
        "var_95": float(var_95),
        "var_99": float(var_99),
        "cvar_95": float(cvar_95),
        "skewness": float(skew),
        "kurtosis": float(kurt),
        "tail_ratio": float(tail_ratio),
        "payoff_ratio": float(min(payoff_ratio, 999.99)),
        "total_trades": total_trades,
        "monthly_returns": monthly_returns,
        "yearly_returns": yearly_returns,
    }


def _empty_metrics() -> dict[str, Any]:
    """Return an empty metrics dictionary."""
    return {
        "total_return": 0.0, "cagr": 0.0, "annualized_volatility": 0.0,
        "sharpe_ratio": 0.0, "sortino_ratio": 0.0, "calmar_ratio": 0.0,
        "max_drawdown": 0.0, "max_drawdown_duration_days": 0,
        "max_drawdown_recovery_days": None, "average_drawdown": 0.0,
        "win_rate": 0.0, "avg_win": 0.0, "avg_loss": 0.0,
        "profit_factor": 0.0, "expectancy": 0.0, "longest_losing_streak": 0,
        "beta": None, "alpha": None, "information_ratio": None,
        "tracking_error": None, "var_95": 0.0, "var_99": 0.0,
        "cvar_95": 0.0, "skewness": 0.0, "kurtosis": 0.0,
        "tail_ratio": 0.0, "payoff_ratio": 0.0, "total_trades": 0,
        "monthly_returns": [], "yearly_returns": [],
    }


def _compute_drawdown_duration(equities: np.ndarray) -> tuple[int, Optional[int]]:
    """Compute max drawdown duration and recovery time."""
    peak = np.maximum.accumulate(equities)
    in_drawdown = equities < peak

    max_duration = 0
    current_duration = 0
    recovery_time = None

    for i in range(len(in_drawdown)):
        if in_drawdown[i]:
            current_duration += 1
            if current_duration > max_duration:
                max_duration = current_duration
                recovery_time = None
        else:
            if current_duration == max_duration and recovery_time is None and current_duration > 0:
                recovery_time = current_duration
            current_duration = 0

    return max_duration, recovery_time


def _longest_losing_streak(pnls: list[float]) -> int:
    """Compute the longest consecutive losing streak."""
    max_streak = 0
    current_streak = 0
    for pnl in pnls:
        if pnl < 0:
            current_streak += 1
            max_streak = max(max_streak, current_streak)
        else:
            current_streak = 0
    return max_streak


def compute_periodic_returns(
    equity_curve: list[dict[str, Any]], period: str
) -> list[dict[str, Any]]:
    """Compute monthly or yearly returns from equity curve."""
    if not equity_curve:
        return []

    if period == "month":
        return _compute_grouped_returns(equity_curve, "month")

    if period == "year":
        return _compute_grouped_returns(equity_curve, "year")

    return []


def _compute_grouped_returns(
    equity_curve: list[dict[str, Any]],
    period: str,
) -> list[dict[str, Any]]:
    """Compute grouped returns using each period's start/end equity."""
    results: list[dict[str, Any]] = []
    current_key: tuple[int, int] | int | None = None
    period_start_equity: float | None = None
    period_end_equity: float | None = None

    for entry in equity_curve:
        entry_date = _coerce_date(entry["date"])
        if entry_date is None:
            continue

        key = (entry_date.year, entry_date.month) if period == "month" else entry_date.year
        equity = float(entry["equity"])

        if current_key is None:
            current_key = key
            period_start_equity = equity
            period_end_equity = equity
            continue

        if key != current_key:
            results.append(_build_period_return(current_key, period_start_equity, period_end_equity))
            current_key = key
            period_start_equity = equity
            period_end_equity = equity
            continue

        period_end_equity = equity

    if current_key is not None and period_start_equity is not None and period_end_equity is not None:
        results.append(_build_period_return(current_key, period_start_equity, period_end_equity))

    return results


def _build_period_return(
    key: tuple[int, int] | int,
    start_equity: float | None,
    end_equity: float | None,
) -> dict[str, Any]:
    """Serialize a grouped return record."""
    start_value = float(start_equity or 0.0)
    end_value = float(end_equity or 0.0)
    period_return = (end_value / start_value) - 1 if start_value > 0 else 0.0

    if isinstance(key, tuple):
        year, month = key
        return {"period": f"{year:04d}-{month:02d}", "return": float(period_return)}

    return {"year": int(key), "return": float(period_return)}


def _coerce_date(value: Any) -> date | None:
    """Parse a date-like value from stored equity records."""
    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None
