"""Execution quality analytics: slippage, fill rate, TCA."""

from typing import Any

import numpy as np


def compute_execution_analytics(
    trades: list[dict[str, Any]],
    equity_curve: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute execution quality analytics.

    Args:
        trades: List of trade records with slippage and commission fields.
        equity_curve: Equity curve for context.

    Returns:
        Execution analytics dictionary.
    """
    if not trades:
        return _empty_execution_analytics()

    slippages = [t.get("slippage", 0.0) for t in trades]
    commissions = [t.get("commission", 0.0) for t in trades]
    entry_prices = [t.get("entry_price", 0.0) for t in trades]
    quantities = [t.get("quantity", 0.0) for t in trades]

    # Slippage in basis points
    slippage_bps = []
    for s, p in zip(slippages, entry_prices):
        if p > 0:
            slippage_bps.append(s / p * 10_000)
        else:
            slippage_bps.append(0.0)

    avg_slippage_bps = float(np.mean(slippage_bps)) if slippage_bps else 0.0
    total_commissions = sum(commissions)

    # Fill rate (assumes all submitted orders were filled - in real systems we'd track rejections)
    fill_rate = 1.0

    # Average fill time (in bars, 1 for market orders)
    avg_fill_time_bars = 1.0

    # Slippage distribution for histogram
    slippage_distribution = _compute_histogram(slippage_bps, n_bins=20)

    # Fill rate by symbol
    fill_rate_by_symbol: dict[str, float] = {}
    symbol_counts: dict[str, int] = {}
    for t in trades:
        symbol = t.get("symbol", "unknown")
        symbol_counts[symbol] = symbol_counts.get(symbol, 0) + 1
        fill_rate_by_symbol[symbol] = 1.0  # All filled in simulation

    # Volume participation rate
    total_volume_traded = sum(q * p for q, p in zip(quantities, entry_prices))
    participation_rates = []
    for t in trades:
        volume = t.get("bar_volume", t.get("volume", 1_000_000))
        if volume > 0:
            participation = t.get("quantity", 0) / volume
            participation_rates.append(participation)

    volume_participation_rate = float(np.mean(participation_rates)) if participation_rates else 0.0

    return {
        "avg_slippage_bps": avg_slippage_bps,
        "total_commissions": total_commissions,
        "fill_rate": fill_rate,
        "avg_fill_time_bars": avg_fill_time_bars,
        "slippage_distribution": slippage_distribution,
        "fill_rate_by_symbol": fill_rate_by_symbol,
        "volume_participation_rate": volume_participation_rate,
    }


def _compute_histogram(values: list[float], n_bins: int = 20) -> list[dict[str, Any]]:
    """Compute histogram data for charting."""
    if not values:
        return []

    arr = np.array(values)
    counts, bin_edges = np.histogram(arr, bins=n_bins)

    result = []
    for i in range(len(counts)):
        result.append({
            "bin_start": float(bin_edges[i]),
            "bin_end": float(bin_edges[i + 1]),
            "count": int(counts[i]),
        })

    return result


def _empty_execution_analytics() -> dict[str, Any]:
    return {
        "avg_slippage_bps": 0.0,
        "total_commissions": 0.0,
        "fill_rate": 0.0,
        "avg_fill_time_bars": 0.0,
        "slippage_distribution": [],
        "fill_rate_by_symbol": {},
        "volume_participation_rate": 0.0,
    }
