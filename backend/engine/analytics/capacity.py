"""Capacity analysis for strategies."""

from typing import Any

import numpy as np


def estimate_capacity(
    trades: list[dict[str, Any]],
    avg_daily_volumes: dict[str, float],
    max_participation_rate: float = 0.01,
) -> dict[str, Any]:
    """Estimate the capacity (max AUM) a strategy can support.

    Uses the volume participation approach: for each symbol,
    the max daily traded value is limited to participation_rate * ADV.

    Args:
        trades: List of trade records.
        avg_daily_volumes: Average daily volume (in shares) per symbol.
        max_participation_rate: Maximum fraction of daily volume.

    Returns:
        Capacity analysis results.
    """
    if not trades:
        return {"estimated_capacity_usd": 0.0, "binding_constraints": [], "per_symbol": {}}

    # Compute peak daily trading per symbol
    from collections import defaultdict

    daily_traded: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for trade in trades:
        symbol = trade.get("symbol", "")
        date_key = str(trade.get("entry_date", ""))
        notional = trade.get("quantity", 0) * trade.get("entry_price", 0)
        daily_traded[symbol][date_key] += notional

    # For each symbol, find the max daily traded notional
    per_symbol: dict[str, dict[str, float]] = {}
    binding_constraints = []

    for symbol, dates in daily_traded.items():
        max_daily_notional = max(dates.values()) if dates else 0
        adv = avg_daily_volumes.get(symbol, 1_000_000)

        # Current participation rate
        avg_price = np.mean([
            t.get("entry_price", 100) for t in trades if t.get("symbol") == symbol
        ]) or 100.0

        adv_notional = adv * avg_price
        current_participation = max_daily_notional / adv_notional if adv_notional > 0 else 1.0

        # Scale factor to reach max participation
        scale_factor = max_participation_rate / current_participation if current_participation > 0 else float('inf')

        per_symbol[symbol] = {
            "max_daily_notional": max_daily_notional,
            "adv_notional": adv_notional,
            "current_participation": current_participation,
            "scale_factor": min(scale_factor, 100.0),
        }

        if current_participation > max_participation_rate * 0.5:
            binding_constraints.append(symbol)

    # Overall capacity: limited by the most constrained symbol
    if per_symbol:
        min_scale = min(s["scale_factor"] for s in per_symbol.values())
        current_capital = sum(
            t.get("quantity", 0) * t.get("entry_price", 0) for t in trades
        ) / max(len(set(t.get("entry_date") for t in trades)), 1)
        estimated_capacity = current_capital * min_scale
    else:
        estimated_capacity = 0.0

    return {
        "estimated_capacity_usd": float(estimated_capacity),
        "binding_constraints": binding_constraints,
        "per_symbol": per_symbol,
    }
