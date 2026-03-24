"""Strategy Intermediate Representation and base classes.

Users write strategies as Python classes inheriting from BaseStrategy.
The IR is a JSON-serializable representation of the compiled strategy.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Optional

import polars as pl


@dataclass
class SignalFrame:
    """Container for signal values per symbol."""
    signals: dict[str, float] = field(default_factory=dict)
    confidences: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __init__(self, signal: Any = None, **kwargs):
        self.signals = {}
        self.confidences = {}
        self.metadata = {}

        if isinstance(signal, dict):
            self.signals = signal
        elif isinstance(signal, (int, float)):
            self.signals = {"default": float(signal)}
        elif signal is not None:
            self.signals = {"default": float(signal)}

        for k, v in kwargs.items():
            if k == "confidence":
                self.confidences = v if isinstance(v, dict) else {"default": v}
            else:
                self.metadata[k] = v

    def get(self, symbol: str, default: float = 0.0) -> float:
        return self.signals.get(symbol, self.signals.get("default", default))


@dataclass
class AllocationFrame:
    """Container for target position weights per symbol."""
    weights: dict[str, float] = field(default_factory=dict)

    def get(self, symbol: str, default: float = 0.0) -> float:
        return self.weights.get(symbol, default)


@dataclass
class PlanTarget:
    """Target definition for a multi-target bracket order."""
    price: float
    quantity_pct: float
    label: str


@dataclass
class TradePlan:
    """Explicit trade plan for timestamp-aware engines."""
    symbol: str
    side: str
    activation_timestamp: datetime
    risk_budget: float
    reward_to_risk: float = 1.0
    targets: list[PlanTarget] = field(default_factory=list)
    session_close_exit: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BracketState:
    """Tracked runtime state for an active or scheduled trade plan."""
    plan: TradePlan
    quantity: float = 0.0
    remaining_quantity: float = 0.0
    entry_price: Optional[float] = None
    stop_price: Optional[float] = None
    status: str = "scheduled"
    entry_timestamp: Optional[datetime] = None
    completed_targets: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class CandidateGate:
    """Strategy-defined screening gate used for candidate funnel analysis."""
    name: str
    passed: bool
    reason: str
    value: Optional[float] = None
    threshold: Optional[float] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class CandidateEvaluation:
    """Candidate screening result for a symbol at a timestamp."""
    symbol: str
    timestamp: datetime
    gates: list[CandidateGate] = field(default_factory=list)
    indicators: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    planned_action: str = "block"


@dataclass
class TradePlanFrame:
    """Container for strategy-generated trade plans and diagnostics."""
    plans: list[TradePlan] = field(default_factory=list)
    evaluations: list[CandidateEvaluation] = field(default_factory=list)


@dataclass
class StrategyData:
    """Data passed to strategy for signal generation."""
    ohlcv: pl.DataFrame
    indicators: dict[str, Any]
    current_date: Any = None
    current_bar_idx: int = 0
    symbol: Optional[str] = None
    current_timestamp: Optional[datetime] = None
    session_date: Optional[date] = None
    current_bar: Optional[dict[str, Any]] = None
    current_bar_snapshot: dict[str, dict[str, Any]] = field(default_factory=dict)
    reference_data: dict[str, Any] = field(default_factory=dict)
    overnight_stats: dict[str, Any] = field(default_factory=dict)
    universe_metadata: dict[str, Any] = field(default_factory=dict)
    all_ohlcv: Optional[pl.DataFrame] = None


class BaseStrategy(ABC):
    """Base class for all trading strategies.

    Users implement generate_signals and optionally size_positions.
    Parameters are declared as class attributes with type annotations.
    """

    # Default parameters - subclasses override these
    warmup_period: int = 0
    entry_threshold: float = 0.0
    exit_threshold: float = 0.0

    def __init__(self, **params):
        """Initialize with optional parameter overrides."""
        for key, value in params.items():
            if hasattr(self, key):
                setattr(self, key, value)

    @abstractmethod
    def generate_signals(self, data: StrategyData) -> SignalFrame:
        """Generate trading signals from data.

        Args:
            data: StrategyData with OHLCV and pre-computed indicators.

        Returns:
            SignalFrame with signal values per symbol.
        """
        ...

    def size_positions(self, signals: SignalFrame, portfolio_state: Any) -> AllocationFrame:
        """Convert signals to target portfolio weights.

        Default implementation: equal weight for all signals above threshold.
        """
        weights = {}
        active = {s: v for s, v in signals.signals.items() if abs(v) >= self.entry_threshold}
        if not active:
            return AllocationFrame(weights=weights)

        n = len(active)
        for symbol, signal in active.items():
            direction = 1.0 if signal > 0 else -1.0
            weights[symbol] = direction / n

        return AllocationFrame(weights=weights)

    def compute_indicators(self, ohlcv: pl.DataFrame) -> dict[str, Any]:
        """Compute strategy-specific indicators.

        Default implementation returns empty dict. Override for custom indicators.
        """
        return {}

    def generate_trade_plans(self, data: StrategyData) -> TradePlanFrame:
        """Generate timestamp-aware trade plans.

        Signal-only daily strategies do not need to override this.
        """
        return TradePlanFrame()

    def get_parameters(self) -> dict[str, Any]:
        """Get current parameter values."""
        params = {}
        for cls in type(self).__mro__:
            if cls is object:
                continue
            for key, value in cls.__dict__.items():
                if (
                    not key.startswith("_")
                    and not callable(value)
                    and not isinstance(value, (classmethod, staticmethod, property))
                    and key not in ("warmup_period", "entry_threshold", "exit_threshold")
                ):
                    params[key] = getattr(self, key)

        # Always include base params
        params["warmup_period"] = self.warmup_period
        params["entry_threshold"] = self.entry_threshold
        params["exit_threshold"] = self.exit_threshold
        return params

    def get_parameter_defaults(self) -> dict[str, Any]:
        """Get baseline parameter values from the nearest strategy ancestor."""
        baseline_cls = self._get_parameter_baseline_class()
        defaults = {}
        for key in self.get_parameters():
            if hasattr(baseline_cls, key):
                defaults[key] = getattr(baseline_cls, key)
        return defaults

    def get_parameter_changes(self) -> list[dict[str, Any]]:
        """Describe parameter overrides relative to the baseline strategy class."""
        defaults = self.get_parameter_defaults()
        changes = []
        for key, value in self.get_parameters().items():
            if key not in defaults:
                continue
            default_value = defaults[key]
            if value != default_value:
                changes.append({
                    "name": key,
                    "current": value,
                    "default": default_value,
                })
        return sorted(changes, key=lambda item: item["name"])

    def get_parameter_baseline_name(self) -> str:
        """Return the strategy class used as the baseline for parameter diffs."""
        return self._get_parameter_baseline_class().__name__

    def _get_parameter_baseline_class(self):
        """Use the nearest strategy ancestor as the parameter baseline."""
        for cls in type(self).__mro__[1:]:
            if issubclass(cls, BaseStrategy) and cls is not BaseStrategy:
                return cls
        return type(self)

    def to_ir(self) -> dict[str, Any]:
        """Serialize strategy to its Intermediate Representation."""
        return {
            "class_name": type(self).__name__,
            "module": type(self).__module__,
            "parameters": self.get_parameters(),
            "parameter_defaults": self.get_parameter_defaults(),
            "parameter_changes": self.get_parameter_changes(),
            "parameter_baseline_class": self.get_parameter_baseline_name(),
            "warmup_period": self.warmup_period,
            "entry_threshold": self.entry_threshold,
            "exit_threshold": self.exit_threshold,
            "supports_trade_plans": type(self).generate_trade_plans is not BaseStrategy.generate_trade_plans,
        }


class SMAStrategy(BaseStrategy):
    """Simple Moving Average crossover strategy.

    Built-in example strategy for testing and demonstration.
    """
    fast_period: int = 10
    slow_period: int = 30
    warmup_period: int = 30
    entry_threshold: float = 0.0
    exit_threshold: float = 0.0

    def compute_indicators(self, ohlcv: pl.DataFrame) -> dict[str, Any]:
        """Compute fast and slow moving averages."""
        indicators = {}
        symbols = ohlcv["symbol"].unique().to_list()
        sort_col = "timestamp" if "timestamp" in ohlcv.columns else "date"

        for symbol in symbols:
            sym_data = ohlcv.filter(pl.col("symbol") == symbol).sort(sort_col)
            closes = sym_data["close"]

            fast_ma = closes.rolling_mean(self.fast_period)
            slow_ma = closes.rolling_mean(self.slow_period)

            indicators[f"sma_fast_{symbol}"] = fast_ma
            indicators[f"sma_slow_{symbol}"] = slow_ma

        return indicators

    def generate_signals(self, data: StrategyData) -> SignalFrame:
        """Generate signal based on SMA crossover."""
        signals = {}

        if data.symbol:
            fast_key = f"sma_fast_{data.symbol}"
            slow_key = f"sma_slow_{data.symbol}"

            fast_val = data.indicators.get(fast_key)
            slow_val = data.indicators.get(slow_key)

            if fast_val is not None and slow_val is not None:
                if hasattr(fast_val, '__len__'):
                    idx = min(data.current_bar_idx, len(fast_val) - 1)
                    fast_v = float(fast_val[idx]) if fast_val[idx] is not None else 0.0
                    slow_v = float(slow_val[idx]) if slow_val[idx] is not None else 0.0
                else:
                    fast_v = float(fast_val)
                    slow_v = float(slow_val)

                if slow_v > 0:
                    signals[data.symbol] = (fast_v - slow_v) / slow_v
                else:
                    signals[data.symbol] = 0.0
            else:
                signals[data.symbol] = 0.0
        else:
            signals["default"] = 0.0

        return SignalFrame(signal=signals)
