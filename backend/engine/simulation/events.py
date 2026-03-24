"""Event types for the event-driven simulation engine."""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any, Optional

from engine.types import BarData, Order, Fill


class EventType(str, Enum):
    MARKET = "market"
    SIGNAL = "signal"
    ORDER = "order"
    FILL = "fill"


@dataclass
class Event:
    """Base event class."""
    event_type: EventType
    timestamp: date | datetime
    priority: int = 0  # Lower = higher priority

    def __lt__(self, other: "Event") -> bool:
        if self.timestamp == other.timestamp:
            return self.priority < other.priority
        return self.timestamp < other.timestamp


@dataclass
class MarketEvent(Event):
    """New market data event."""
    bar: Optional[BarData] = None
    event_type: EventType = field(default=EventType.MARKET, init=False)
    priority: int = field(default=0, init=False)


@dataclass
class SignalEvent(Event):
    """Strategy generated a signal."""
    symbol: str = ""
    signal_value: float = 0.0
    target_weight: Optional[float] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    event_type: EventType = field(default=EventType.SIGNAL, init=False)
    priority: int = field(default=1, init=False)


@dataclass
class OrderEvent(Event):
    """Order placed by portfolio manager."""
    order: Optional[Order] = None
    event_type: EventType = field(default=EventType.ORDER, init=False)
    priority: int = field(default=2, init=False)


@dataclass
class FillEvent(Event):
    """Order filled by broker."""
    fill: Optional[Fill] = None
    event_type: EventType = field(default=EventType.FILL, init=False)
    priority: int = field(default=3, init=False)
