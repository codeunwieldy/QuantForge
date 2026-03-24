"""Core type definitions for the backtesting engine."""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import Enum
from typing import Any, Optional


class EngineType(str, Enum):
    VECTORIZED = "vectorized"
    EVENT_DRIVEN = "event_driven"
    MARKET_REPLAY = "market_replay"


class OrderAction(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    BLOCK = "block"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class CommissionModel(str, Enum):
    FIXED = "fixed"
    PER_SHARE = "per_share"
    PERCENTAGE = "percentage"


class SlippageModel(str, Enum):
    FIXED = "fixed"
    VOLUME_SHARE = "volume_share"
    SPREAD = "spread"


class BacktestStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    CANCELLING = "cancelling"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class BacktestConfig:
    """Full configuration for a backtest run."""
    start_date: date
    end_date: date
    symbols: list[str] = field(default_factory=list)
    initial_capital: float = 1_000_000.0
    benchmark_symbol: Optional[str] = None
    frequency: str = "1d"
    start_datetime: Optional[datetime] = None
    end_datetime: Optional[datetime] = None
    timezone: str = "America/New_York"
    session_start: str = "09:30"
    session_end: str = "16:00"
    universe_mode: str = "static"
    universe_name: Optional[str] = None
    data_provider: str = "local"
    metadata: dict[str, Any] = field(default_factory=dict)

    # Commission
    commission_model: CommissionModel = CommissionModel.PER_SHARE
    commission_value: float = 0.005

    # Slippage
    slippage_model: SlippageModel = SlippageModel.FIXED
    slippage_value: float = 5.0  # in bps for fixed

    # Risk limits
    max_position_pct: float = 0.1
    max_portfolio_heat: float = 1.0
    drawdown_halt_threshold: float = 0.25
    max_sector_concentration: float = 0.3

    # Short selling
    allow_short: bool = False
    borrow_rate_bps: float = 50.0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BacktestConfig":
        """Create from a dictionary, handling date parsing."""
        data = data.copy()
        for key in ("start_date", "end_date"):
            if isinstance(data.get(key), str):
                data[key] = date.fromisoformat(data[key])
        for key in ("start_datetime", "end_datetime"):
            if isinstance(data.get(key), str):
                data[key] = datetime.fromisoformat(data[key])
        if "commission_model" in data and isinstance(data["commission_model"], str):
            data["commission_model"] = CommissionModel(data["commission_model"])
        if "slippage_model" in data and isinstance(data["slippage_model"], str):
            data["slippage_model"] = SlippageModel(data["slippage_model"])
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    @property
    def is_intraday(self) -> bool:
        return self.frequency != "1d"

    @property
    def effective_start(self) -> datetime:
        return self.start_datetime or datetime.combine(self.start_date, time.min)

    @property
    def effective_end(self) -> datetime:
        return self.end_datetime or datetime.combine(self.end_date, time.max)


@dataclass
class Position:
    """Current position in a single instrument."""
    symbol: str
    quantity: float = 0.0
    avg_entry_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    market_value: float = 0.0

    @property
    def is_long(self) -> bool:
        return self.quantity > 0

    @property
    def is_short(self) -> bool:
        return self.quantity < 0

    @property
    def is_flat(self) -> bool:
        return self.quantity == 0

    @property
    def notional(self) -> float:
        return abs(self.quantity * self.avg_entry_price)


@dataclass
class PortfolioState:
    """Current state of the portfolio."""
    cash: float
    equity: float
    positions: dict[str, Position] = field(default_factory=dict)
    timestamp: Optional[datetime] = None

    @property
    def total_value(self) -> float:
        return self.cash + sum(p.market_value for p in self.positions.values())

    @property
    def invested_pct(self) -> float:
        total = self.total_value
        if total <= 0:
            return 0.0
        return sum(abs(p.market_value) for p in self.positions.values()) / total

    def get_position(self, symbol: str) -> Position:
        if symbol not in self.positions:
            self.positions[symbol] = Position(symbol=symbol)
        return self.positions[symbol]

    def to_dict(self) -> dict[str, float]:
        return {
            "cash": self.cash,
            "equity": self.equity,
            "total_value": self.total_value,
            "invested_pct": self.invested_pct,
            "n_positions": len([p for p in self.positions.values() if not p.is_flat]),
        }


@dataclass
class Order:
    """An order to be executed."""
    symbol: str
    action: OrderAction
    quantity: float
    order_type: OrderType = OrderType.MARKET
    limit_price: Optional[float] = None
    stop_price: Optional[float] = None
    timestamp: Optional[datetime] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Fill:
    """Result of order execution."""
    symbol: str
    action: OrderAction
    quantity: float
    fill_price: float
    slippage: float
    commission: float
    timestamp: Optional[datetime] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def total_cost(self) -> float:
        return self.fill_price * self.quantity + self.commission


@dataclass
class TradeRecord:
    """Completed round-trip trade."""
    symbol: str
    entry_date: date
    exit_date: date
    action: str  # "long" or "short"
    quantity: float
    entry_price: float
    exit_price: float
    pnl: float
    pnl_pct: float
    hold_period: int
    slippage: float
    commission: float
    entry_timestamp: Optional[datetime] = None
    exit_timestamp: Optional[datetime] = None
    hold_minutes: Optional[int] = None
    exit_reason: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BarData:
    """OHLCV data for a single bar."""
    timestamp: datetime
    session_date: date
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    adj_close: Optional[float] = None
    adj_factor: float = 1.0
    dividend: float = 0.0
    split_factor: float = 1.0

    @property
    def date(self) -> date:
        return self.session_date


@dataclass
class SignalResult:
    """Signal generated by a strategy for a symbol."""
    symbol: str
    value: float
    confidence: float = 1.0
    target_weight: Optional[float] = None
    metadata: dict[str, Any] = field(default_factory=dict)
