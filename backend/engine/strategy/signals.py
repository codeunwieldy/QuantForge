"""Signal generation and processing utilities."""

from typing import Any, Optional

import numpy as np
import polars as pl

from engine.strategy.ir import SignalFrame


class SignalProcessor:
    """Processes and transforms raw signals before portfolio construction."""

    @staticmethod
    def normalize_signals(signals: SignalFrame) -> SignalFrame:
        """Normalize signal values to [-1, 1] range using z-score."""
        values = list(signals.signals.values())
        if not values:
            return signals

        arr = np.array(values)
        mean = np.mean(arr)
        std = np.std(arr)

        if std < 1e-10:
            normalized = {k: 0.0 for k in signals.signals}
        else:
            z_scores = (arr - mean) / std
            # Clip to [-3, 3] then map to [-1, 1]
            clipped = np.clip(z_scores / 3.0, -1.0, 1.0)
            normalized = dict(zip(signals.signals.keys(), clipped.tolist()))

        return SignalFrame(signal=normalized)

    @staticmethod
    def rank_signals(signals: SignalFrame) -> SignalFrame:
        """Convert signals to cross-sectional ranks in [0, 1]."""
        items = sorted(signals.signals.items(), key=lambda x: x[1])
        n = len(items)
        if n == 0:
            return signals

        ranked = {}
        for i, (symbol, _) in enumerate(items):
            ranked[symbol] = i / max(n - 1, 1)

        return SignalFrame(signal=ranked)

    @staticmethod
    def winsorize_signals(signals: SignalFrame, percentile: float = 0.05) -> SignalFrame:
        """Winsorize signals by clipping to percentile bounds."""
        values = list(signals.signals.values())
        if not values:
            return signals

        arr = np.array(values)
        lower = np.percentile(arr, percentile * 100)
        upper = np.percentile(arr, (1 - percentile) * 100)
        clipped = np.clip(arr, lower, upper)

        winsorized = dict(zip(signals.signals.keys(), clipped.tolist()))
        return SignalFrame(signal=winsorized)

    @staticmethod
    def decay_signal(
        current_signal: float,
        previous_signal: float,
        decay_factor: float = 0.5,
    ) -> float:
        """Apply exponential decay to blend current and previous signals."""
        return decay_factor * current_signal + (1 - decay_factor) * previous_signal

    @staticmethod
    def combine_signals(
        signal_frames: list[SignalFrame],
        weights: Optional[list[float]] = None,
    ) -> SignalFrame:
        """Combine multiple signal frames with optional weights."""
        if not signal_frames:
            return SignalFrame()

        if weights is None:
            weights = [1.0 / len(signal_frames)] * len(signal_frames)

        # Normalize weights
        total_weight = sum(weights)
        weights = [w / total_weight for w in weights]

        # Get all symbols
        all_symbols = set()
        for sf in signal_frames:
            all_symbols.update(sf.signals.keys())

        combined = {}
        for symbol in all_symbols:
            value = 0.0
            for sf, w in zip(signal_frames, weights):
                value += sf.get(symbol, 0.0) * w
            combined[symbol] = value

        return SignalFrame(signal=combined)

    @staticmethod
    def filter_by_threshold(
        signals: SignalFrame,
        min_abs_value: float = 0.0,
    ) -> SignalFrame:
        """Filter out signals below an absolute value threshold."""
        filtered = {
            k: v for k, v in signals.signals.items()
            if abs(v) >= min_abs_value
        }
        return SignalFrame(signal=filtered)

    @staticmethod
    def apply_cooldown(
        signals: SignalFrame,
        last_trade_dates: dict[str, int],
        current_bar_idx: int,
        cooldown_bars: int = 5,
    ) -> SignalFrame:
        """Zero out signals for symbols that traded recently."""
        filtered = {}
        for symbol, value in signals.signals.items():
            last_trade = last_trade_dates.get(symbol, -cooldown_bars - 1)
            if current_bar_idx - last_trade >= cooldown_bars:
                filtered[symbol] = value
            else:
                filtered[symbol] = 0.0
        return SignalFrame(signal=filtered)
