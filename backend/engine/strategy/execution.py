"""Order execution simulation."""

from typing import Optional

from engine.models.fees import FeeModel, PerShareFeeModel
from engine.models.slippage import SlippageModel as SlippageModelBase, FixedSlippageModel
from engine.types import BacktestConfig, BarData, Fill, Order, OrderAction


class ExecutionEngine:
    """Simulates order execution with slippage and fees."""

    def __init__(
        self,
        slippage_model: Optional[SlippageModelBase] = None,
        fee_model: Optional[FeeModel] = None,
    ):
        self.slippage_model = slippage_model or FixedSlippageModel(5.0)
        self.fee_model = fee_model or PerShareFeeModel(0.005)

    def execute_order(self, order: Order, bar: BarData) -> Optional[Fill]:
        """Execute an order against a bar of data.

        Returns a Fill if the order can be executed, None otherwise.
        """
        if order.quantity <= 0:
            return None

        # Determine base price
        if order.order_type.value == "market":
            base_price = bar.close
        elif order.order_type.value == "limit":
            if order.limit_price is None:
                return None
            if order.action == OrderAction.BUY and bar.low <= order.limit_price:
                base_price = min(order.limit_price, bar.close)
            elif order.action == OrderAction.SELL and bar.high >= order.limit_price:
                base_price = max(order.limit_price, bar.close)
            else:
                return None
        else:
            base_price = bar.close

        # Apply slippage
        slippage_amount = self.slippage_model.compute_slippage(
            price=base_price,
            quantity=order.quantity,
            volume=bar.volume,
            action=order.action.value,
        )

        if order.action == OrderAction.BUY:
            fill_price = base_price + slippage_amount
        else:
            fill_price = base_price - slippage_amount

        # Ensure fill price is within bar range
        fill_price = max(bar.low, min(bar.high, fill_price))

        # Check volume constraint (max 10% of bar volume)
        max_shares = int(bar.volume * 0.1) if bar.volume > 0 else order.quantity
        fill_quantity = min(order.quantity, max_shares)

        if fill_quantity <= 0:
            return None

        # Compute commission
        commission = self.fee_model.compute_fee(
            price=fill_price,
            quantity=fill_quantity,
        )

        return Fill(
            symbol=order.symbol,
            action=order.action,
            quantity=fill_quantity,
            fill_price=fill_price,
            slippage=slippage_amount,
            commission=commission,
            timestamp=bar.timestamp,
        )

    @staticmethod
    def from_config(config: BacktestConfig) -> "ExecutionEngine":
        """Create an ExecutionEngine from a BacktestConfig."""
        from engine.models.slippage import create_slippage_model
        from engine.models.fees import create_fee_model

        slippage = create_slippage_model(config.slippage_model.value, config.slippage_value)
        fees = create_fee_model(config.commission_model.value, config.commission_value)

        return ExecutionEngine(slippage_model=slippage, fee_model=fees)
