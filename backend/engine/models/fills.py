"""Fill simulation utilities for different order types."""

from dataclasses import dataclass
from typing import Optional

from engine.types import BarData, Fill, Order, OrderAction, OrderType


@dataclass
class OrderBookLevel:
    """Single level in a simulated order book."""
    price: float
    quantity: float
    order_count: int = 1


class FillSimulator:
    """Simulates order fills with realistic market microstructure."""

    def __init__(
        self,
        max_participation_rate: float = 0.1,
        partial_fills: bool = True,
    ):
        self.max_participation_rate = max_participation_rate
        self.partial_fills = partial_fills

    def simulate_market_order(
        self, order: Order, bar: BarData
    ) -> Optional[Fill]:
        """Simulate a market order fill."""
        if bar.volume <= 0:
            return None

        # Max fillable quantity based on participation
        max_qty = bar.volume * self.max_participation_rate
        fill_qty = min(order.quantity, max_qty)

        if not self.partial_fills and fill_qty < order.quantity:
            return None

        if fill_qty <= 0:
            return None

        # Use VWAP approximation as fill price
        vwap_approx = (bar.high + bar.low + bar.close) / 3

        return Fill(
            symbol=order.symbol,
            action=order.action,
            quantity=fill_qty,
            fill_price=vwap_approx,
            slippage=abs(vwap_approx - bar.close),
            commission=0.0,  # Commission computed separately
            timestamp=bar.timestamp,
        )

    def simulate_limit_order(
        self, order: Order, bar: BarData
    ) -> Optional[Fill]:
        """Simulate a limit order fill."""
        if order.limit_price is None:
            return None

        if order.action == OrderAction.BUY:
            # Buy limit: fills if price goes to or below limit
            if bar.low > order.limit_price:
                return None
            fill_price = min(order.limit_price, bar.open)
        else:
            # Sell limit: fills if price goes to or above limit
            if bar.high < order.limit_price:
                return None
            fill_price = max(order.limit_price, bar.open)

        # Apply volume constraint
        max_qty = bar.volume * self.max_participation_rate
        fill_qty = min(order.quantity, max_qty)

        if not self.partial_fills and fill_qty < order.quantity:
            return None

        if fill_qty <= 0:
            return None

        return Fill(
            symbol=order.symbol,
            action=order.action,
            quantity=fill_qty,
            fill_price=fill_price,
            slippage=abs(fill_price - order.limit_price),
            commission=0.0,
            timestamp=bar.timestamp,
        )

    def simulate_stop_order(
        self, order: Order, bar: BarData
    ) -> Optional[Fill]:
        """Simulate a stop order fill."""
        if order.stop_price is None:
            return None

        if order.action == OrderAction.BUY:
            # Buy stop: triggers if price rises to stop level
            if bar.high < order.stop_price:
                return None
            fill_price = max(order.stop_price, bar.open)
        else:
            # Sell stop: triggers if price falls to stop level
            if bar.low > order.stop_price:
                return None
            fill_price = min(order.stop_price, bar.open)

        # Ensure fill price is within bar range
        fill_price = max(bar.low, min(bar.high, fill_price))

        max_qty = bar.volume * self.max_participation_rate
        fill_qty = min(order.quantity, max_qty)

        if not self.partial_fills and fill_qty < order.quantity:
            return None

        if fill_qty <= 0:
            return None

        return Fill(
            symbol=order.symbol,
            action=order.action,
            quantity=fill_qty,
            fill_price=fill_price,
            slippage=abs(fill_price - order.stop_price),
            commission=0.0,
            timestamp=bar.timestamp,
        )

    def simulate_fill(self, order: Order, bar: BarData) -> Optional[Fill]:
        """Route to the appropriate fill simulation method."""
        if order.order_type == OrderType.MARKET:
            return self.simulate_market_order(order, bar)
        elif order.order_type == OrderType.LIMIT:
            return self.simulate_limit_order(order, bar)
        elif order.order_type == OrderType.STOP:
            return self.simulate_stop_order(order, bar)
        else:
            return self.simulate_market_order(order, bar)
