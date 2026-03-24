"""Fee/commission models for execution simulation."""

from abc import ABC, abstractmethod
from typing import Optional


class FeeModel(ABC):
    """Abstract base class for commission/fee models."""

    @abstractmethod
    def compute_fee(self, price: float, quantity: float) -> float:
        """Compute the commission fee for a trade."""
        ...


class FixedFeeModel(FeeModel):
    """Fixed fee per trade regardless of size."""

    def __init__(self, fee_per_trade: float = 5.0):
        self.fee_per_trade = fee_per_trade

    def compute_fee(self, price: float, quantity: float) -> float:
        return self.fee_per_trade


class PerShareFeeModel(FeeModel):
    """Per-share commission model.

    fee = fee_per_share * quantity
    With optional minimum per trade.
    """

    def __init__(self, fee_per_share: float = 0.005, min_per_trade: float = 1.0):
        self.fee_per_share = fee_per_share
        self.min_per_trade = min_per_trade

    def compute_fee(self, price: float, quantity: float) -> float:
        fee = self.fee_per_share * quantity
        return max(fee, self.min_per_trade)


class PercentageFeeModel(FeeModel):
    """Percentage of notional value commission model.

    fee = price * quantity * fee_bps / 10000
    """

    def __init__(self, fee_bps: float = 5.0, min_per_trade: float = 1.0):
        self.fee_bps = fee_bps
        self.min_per_trade = min_per_trade

    def compute_fee(self, price: float, quantity: float) -> float:
        notional = price * quantity
        fee = notional * self.fee_bps / 10_000
        return max(fee, self.min_per_trade)


class TieredFeeModel(FeeModel):
    """Volume-based tiered commission model.

    Lower tiers provide volume discounts.
    """

    def __init__(
        self,
        tiers: Optional[list[tuple[int, float]]] = None,
        min_per_trade: float = 1.0,
    ):
        # tiers: list of (volume_threshold, fee_per_share)
        self.tiers = tiers or [
            (0, 0.0035),
            (300_000, 0.0020),
            (3_000_000, 0.0015),
            (20_000_000, 0.0010),
        ]
        self.min_per_trade = min_per_trade
        self._cumulative_volume: float = 0

    def compute_fee(self, price: float, quantity: float) -> float:
        # Find applicable tier based on cumulative volume
        rate = self.tiers[0][1]
        for threshold, tier_rate in self.tiers:
            if self._cumulative_volume >= threshold:
                rate = tier_rate

        self._cumulative_volume += quantity
        fee = rate * quantity
        return max(fee, self.min_per_trade)

    def reset_period(self) -> None:
        """Reset cumulative volume for new billing period."""
        self._cumulative_volume = 0


def create_fee_model(model_type: str, value: float) -> FeeModel:
    """Factory function to create fee models."""
    if model_type == "fixed":
        return FixedFeeModel(fee_per_trade=value)
    elif model_type == "per_share":
        return PerShareFeeModel(fee_per_share=value)
    elif model_type == "percentage":
        return PercentageFeeModel(fee_bps=value)
    else:
        return PerShareFeeModel(fee_per_share=value)
