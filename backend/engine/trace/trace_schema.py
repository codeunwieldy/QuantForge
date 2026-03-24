"""Decision trace data structures."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Optional


@dataclass
class GateResult:
    """Result of evaluating a single decision gate."""
    gate_name: str
    passed: bool
    reason: str
    value: Optional[float] = None
    threshold: Optional[float] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        result = {
            "gate_name": self.gate_name,
            "passed": self.passed,
            "reason": self.reason,
        }
        if self.value is not None:
            result["value"] = self.value
        if self.threshold is not None:
            result["threshold"] = self.threshold
        if self.metadata:
            result["metadata"] = self.metadata
        return result


@dataclass
class OrderDecision:
    """The final order decision for a bar/symbol."""
    action: str  # "buy", "sell", "hold", "block"
    quantity: Optional[float] = None
    price: Optional[float] = None
    blocked_by: Optional[str] = None
    fill_price: Optional[float] = None
    fill_quantity: Optional[float] = None
    slippage: Optional[float] = None
    commission: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "quantity": self.quantity,
            "price": self.price,
            "blocked_by": self.blocked_by,
            "fill_price": self.fill_price,
            "fill_quantity": self.fill_quantity,
            "slippage": self.slippage,
            "commission": self.commission,
        }


@dataclass
class DecisionTrace:
    """Complete decision trace for one bar/symbol evaluation."""
    backtest_id: str
    date: date
    timestamp: Optional[datetime]
    symbol: str
    bar_open: float
    bar_high: float
    bar_low: float
    bar_close: float
    bar_volume: int
    gates: list[GateResult]
    order: OrderDecision
    portfolio_state: dict[str, float]
    indicators: dict[str, float]
    timestamp_ns: int
    trace_type: str = "decision"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "backtest_id": self.backtest_id,
            "date": self.date.isoformat(),
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "symbol": self.symbol,
            "bar_open": self.bar_open,
            "bar_high": self.bar_high,
            "bar_low": self.bar_low,
            "bar_close": self.bar_close,
            "bar_volume": self.bar_volume,
            "gates": [g.to_dict() for g in self.gates],
            "order": self.order.to_dict(),
            "portfolio_state": self.portfolio_state,
            "indicators": self.indicators,
            "timestamp_ns": self.timestamp_ns,
            "trace_type": self.trace_type,
            "metadata": self.metadata,
        }

    @property
    def gates_passed(self) -> int:
        return sum(1 for g in self.gates if g.passed)

    @property
    def gates_failed(self) -> int:
        return sum(1 for g in self.gates if not g.passed)

    @property
    def action(self) -> str:
        return self.order.action

    @property
    def signal_value(self) -> Optional[float]:
        for gate in self.gates:
            if gate.gate_name == "signal_evaluation":
                return gate.value
        return None
