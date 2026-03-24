"""Portfolio construction and management."""

from typing import Any, Optional

import numpy as np

from engine.strategy.ir import AllocationFrame, SignalFrame
from engine.types import BacktestConfig, Order, OrderAction, OrderType, PortfolioState, Position


class PortfolioConstructor:
    """Converts target allocations into orders while respecting risk limits."""

    def __init__(self, config: BacktestConfig):
        self.config = config

    def compute_target_positions(
        self,
        allocation: AllocationFrame,
        portfolio: PortfolioState,
        prices: dict[str, float],
    ) -> dict[str, float]:
        """Compute target share quantities from allocation weights."""
        total_value = portfolio.total_value
        targets = {}

        for symbol, weight in allocation.weights.items():
            if symbol not in prices or prices[symbol] <= 0:
                continue

            # Enforce max position size
            capped_weight = np.clip(weight, -self.config.max_position_pct, self.config.max_position_pct)

            # If short selling not allowed, clip negative weights
            if not self.config.allow_short and capped_weight < 0:
                capped_weight = 0.0

            target_value = total_value * capped_weight
            target_shares = target_value / prices[symbol]
            targets[symbol] = target_shares

        return targets

    def generate_orders(
        self,
        target_positions: dict[str, float],
        portfolio: PortfolioState,
        prices: dict[str, float],
    ) -> list[Order]:
        """Generate orders to move from current to target positions."""
        orders = []

        # Close positions not in target
        for symbol, position in portfolio.positions.items():
            if not position.is_flat and symbol not in target_positions:
                action = OrderAction.SELL if position.is_long else OrderAction.BUY
                orders.append(Order(
                    symbol=symbol,
                    action=action,
                    quantity=abs(position.quantity),
                    order_type=OrderType.MARKET,
                ))

        # Adjust existing and open new positions
        for symbol, target_qty in target_positions.items():
            current = portfolio.get_position(symbol)
            delta = target_qty - current.quantity

            if abs(delta) < 0.01:  # Skip tiny adjustments
                continue

            if delta > 0:
                action = OrderAction.BUY
            else:
                action = OrderAction.SELL

            orders.append(Order(
                symbol=symbol,
                action=action,
                quantity=abs(delta),
                order_type=OrderType.MARKET,
            ))

        return orders

    def check_portfolio_heat(self, portfolio: PortfolioState) -> bool:
        """Check if portfolio heat (total invested %) is within limits."""
        return portfolio.invested_pct <= self.config.max_portfolio_heat

    def check_drawdown_halt(
        self, current_equity: float, peak_equity: float
    ) -> bool:
        """Check if current drawdown exceeds halt threshold."""
        if peak_equity <= 0:
            return True
        drawdown = (peak_equity - current_equity) / peak_equity
        return drawdown < self.config.drawdown_halt_threshold

    def check_position_limit(
        self, symbol: str, proposed_value: float, portfolio: PortfolioState
    ) -> bool:
        """Check if a proposed position is within the max position size."""
        total = portfolio.total_value
        if total <= 0:
            return False
        position_pct = abs(proposed_value) / total
        return position_pct <= self.config.max_position_pct

    def rebalance_to_weights(
        self,
        weights: dict[str, float],
        portfolio: PortfolioState,
        prices: dict[str, float],
    ) -> list[Order]:
        """Full rebalance: compute targets and generate orders."""
        allocation = AllocationFrame(weights=weights)
        targets = self.compute_target_positions(allocation, portfolio, prices)
        return self.generate_orders(targets, portfolio, prices)
