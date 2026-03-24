"""Backtest API schemas."""

from datetime import date, datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.api.schemas.common import BaseSchema


class BacktestConfig(BaseModel):
    """Backtest configuration."""
    start_date: date
    end_date: date
    symbols: list[str] = Field(default_factory=list)
    initial_capital: float = Field(default=1_000_000.0, gt=0)
    benchmark_symbol: Optional[str] = None
    frequency: str = Field(default="1d")
    start_datetime: Optional[datetime] = None
    end_datetime: Optional[datetime] = None
    timezone: str = Field(default="America/New_York")
    session_start: str = Field(default="09:30")
    session_end: str = Field(default="16:00")
    universe_mode: str = Field(default="static", pattern="^(static|snapshot)$")
    universe_name: Optional[str] = None
    data_provider: str = Field(default="local", pattern="^(local|polygon)$")

    # Commission
    commission_model: str = Field(default="per_share", pattern="^(fixed|per_share|percentage)$")
    commission_value: float = Field(default=0.005, ge=0)

    # Slippage
    slippage_model: str = Field(default="fixed", pattern="^(fixed|volume_share|spread)$")
    slippage_value: float = Field(default=5.0, ge=0)

    # Risk settings
    max_position_pct: float = Field(default=0.1, gt=0, le=1.0)
    max_portfolio_heat: float = Field(default=1.0, gt=0, le=1.0)
    drawdown_halt_threshold: float = Field(default=0.25, gt=0, le=1.0)
    max_sector_concentration: float = Field(default=0.3, gt=0, le=1.0)

    # Short selling
    allow_short: bool = False
    borrow_rate_bps: float = Field(default=50.0, ge=0)


class BacktestRunRequest(BaseModel):
    """Request to run a backtest."""
    strategy_id: UUID
    engine: str = Field(default="vectorized", pattern="^(vectorized|event_driven|market_replay)$")
    config: BacktestConfig
    snapshot_id: Optional[UUID] = None


class BacktestResponse(BaseSchema):
    """Backtest response schema."""
    id: UUID
    user_id: UUID
    strategy_id: UUID
    snapshot_id: Optional[UUID]
    engine: str
    config: dict[str, Any]
    status: str
    progress: float
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    results_path: Optional[str]
    trace_path: Optional[str]
    created_at: datetime


class BacktestListItem(BaseSchema):
    """Lightweight backtest item for list views."""
    id: UUID
    strategy_id: UUID
    engine: str
    status: str
    progress: float
    created_at: datetime
    completed_at: Optional[datetime]
    strategy_name: Optional[str] = None


class BacktestResultsResponse(BaseModel):
    """Full backtest results."""
    backtest_id: UUID
    metrics: dict[str, Any]
    equity_curve: list[dict[str, Any]]
    monthly_returns: list[dict[str, Any]]
    drawdown_series: list[dict[str, Any]]


class TradeRecord(BaseModel):
    """Individual trade record."""
    trade_id: str
    symbol: str
    entry_date: str
    exit_date: str
    action: str
    quantity: float
    entry_price: float
    exit_price: float
    pnl: float
    pnl_pct: float
    hold_period: int
    slippage: float = 0.0
    commission: float = 0.0
    entry_timestamp: Optional[str] = None
    exit_timestamp: Optional[str] = None
    hold_minutes: Optional[int] = None
    exit_reason: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DecisionTraceRecord(BaseModel):
    """Decision trace record for API response."""
    trace_id: str | None = None
    date: str
    timestamp: Optional[str] = None
    trace_type: str = "decision"
    symbol: str
    action: str
    signal_value: Optional[float] = None
    gates_passed: int
    gates_failed: int
    gates: list[dict[str, Any]]
    fill_price: Optional[float] = None
    indicators: dict[str, float] = Field(default_factory=dict)
    portfolio_state: dict[str, float] = Field(default_factory=dict)
    bar_open: float = 0.0
    bar_high: float = 0.0
    bar_low: float = 0.0
    bar_close: float = 0.0
    bar_volume: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class BacktestProgressEvent(BaseModel):
    """WebSocket progress event."""
    type: str  # "progress", "completed", "cancelled", "error"
    progress: Optional[float] = None
    message: Optional[str] = None
    results_summary: Optional[dict[str, Any]] = None


class TradeDetailWindow(BaseModel):
    """Chart window metadata for the trade drilldown view."""
    session_start: str
    session_end: str
    zoom_start: str
    zoom_end: str
    timezone: str
    frequency: str


class TradeOverlayLine(BaseModel):
    """Horizontal price level rendered in the trade detail chart."""
    id: str
    label: str
    value: float
    color: str
    style: str = "solid"
    source: str = "generic"


class TradeOverlaySeriesPoint(BaseModel):
    """Single chart point for an overlay series."""
    time: str
    value: float


class TradeOverlaySeries(BaseModel):
    """Line-style overlay series such as EMA."""
    id: str
    label: str
    color: str
    source: str = "generic"
    points: list[TradeOverlaySeriesPoint] = Field(default_factory=list)


class TradeOverlayZone(BaseModel):
    """Rectangular price zone such as an FVG."""
    id: str
    label: str
    start_time: str
    end_time: str
    lower: float
    upper: float
    color: str
    source: str = "generic"


class TradeOverlayMarker(BaseModel):
    """Marker placed on a specific bar."""
    id: str
    time: str
    price: float
    position: str
    shape: str
    color: str
    text: str
    source: str = "generic"


class TradeOverlayAnnotation(BaseModel):
    """Text annotation anchored to a price/time coordinate."""
    id: str
    time: str
    price: float
    title: str
    body: str
    anchor: str = "top"
    source: str = "generic"


class TradeOverlayPayload(BaseModel):
    """All overlay content for the trade detail page."""
    lines: list[TradeOverlayLine] = Field(default_factory=list)
    series: list[TradeOverlaySeries] = Field(default_factory=list)
    zones: list[TradeOverlayZone] = Field(default_factory=list)
    markers: list[TradeOverlayMarker] = Field(default_factory=list)
    annotations: list[TradeOverlayAnnotation] = Field(default_factory=list)


class TradeChartTooling(BaseModel):
    """Chart tooling configuration for the frontend workspace."""
    drawing_tools: list[str] = Field(default_factory=list)
    persistence: str = "session"


class TradeDetailResponse(BaseModel):
    """Chart-ready trade detail response."""
    trade: TradeRecord
    window: TradeDetailWindow
    candles: list[dict[str, Any]] = Field(default_factory=list)
    overlays: TradeOverlayPayload
    tooling: TradeChartTooling
