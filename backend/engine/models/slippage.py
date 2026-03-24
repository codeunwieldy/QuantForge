"""Slippage models for execution simulation."""

from abc import ABC, abstractmethod
import math


class SlippageModel(ABC):
    """Abstract base class for slippage models."""

    @abstractmethod
    def compute_slippage(
        self,
        price: float,
        quantity: float,
        volume: int,
        action: str = "buy",
    ) -> float:
        """Compute the slippage amount (positive = cost).

        Returns the absolute price impact (in price units, not bps).
        """
        ...


class FixedSlippageModel(SlippageModel):
    """Fixed basis-point slippage applied to every fill.

    slippage = price * slippage_bps / 10000
    """

    def __init__(self, slippage_bps: float = 5.0):
        self.slippage_bps = slippage_bps

    def compute_slippage(
        self,
        price: float,
        quantity: float,
        volume: int,
        action: str = "buy",
    ) -> float:
        return price * self.slippage_bps / 10_000


class VolumeShareSlippageModel(SlippageModel):
    """Volume-share impact model.

    slippage = price * k * sqrt(order_size / adv)

    Where:
    - k is the impact coefficient (default 0.1)
    - adv is average daily volume (approximated by current bar volume)
    """

    def __init__(self, impact_coefficient: float = 0.1):
        self.k = impact_coefficient

    def compute_slippage(
        self,
        price: float,
        quantity: float,
        volume: int,
        action: str = "buy",
    ) -> float:
        if volume <= 0:
            return price * 0.01  # 1% penalty for zero volume

        participation = quantity / volume
        impact = self.k * math.sqrt(participation)
        return price * impact


class SpreadSlippageModel(SlippageModel):
    """Spread-based slippage model.

    Applies half the bid-ask spread as the slippage cost.
    Spread is estimated as a fraction of price based on volume.
    """

    def __init__(self, base_spread_bps: float = 10.0, volume_decay: float = 0.5):
        self.base_spread_bps = base_spread_bps
        self.volume_decay = volume_decay

    def compute_slippage(
        self,
        price: float,
        quantity: float,
        volume: int,
        action: str = "buy",
    ) -> float:
        # Estimate spread: wider for low-volume, tighter for high-volume
        if volume > 0:
            volume_factor = max(0.1, 1.0 - self.volume_decay * math.log10(max(volume, 1)) / 8)
        else:
            volume_factor = 2.0

        spread_bps = self.base_spread_bps * volume_factor
        half_spread = price * spread_bps / 10_000 / 2
        return half_spread


def create_slippage_model(model_type: str, value: float) -> SlippageModel:
    """Factory function to create slippage models."""
    if model_type == "fixed":
        return FixedSlippageModel(slippage_bps=value)
    elif model_type == "volume_share":
        return VolumeShareSlippageModel(impact_coefficient=value)
    elif model_type == "spread":
        return SpreadSlippageModel(base_spread_bps=value)
    else:
        return FixedSlippageModel(slippage_bps=value)
