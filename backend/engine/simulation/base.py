"""Base simulation engine interface."""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Optional

import polars as pl

from engine.strategy.ir import BaseStrategy
from engine.types import BacktestConfig, PortfolioState, TradeRecord


@dataclass
class BacktestResult:
    """Complete results from a backtest run."""
    backtest_id: str
    config: BacktestConfig
    equity_curve: list[dict[str, Any]] = field(default_factory=list)
    trades: list[TradeRecord] = field(default_factory=list)
    portfolio_series: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    traces_df: Optional[pl.DataFrame] = None
    portfolio_df: Optional[pl.DataFrame] = None
    trades_df: Optional[pl.DataFrame] = None
    total_bars_processed: int = 0
    execution_time_seconds: float = 0.0

    def to_equity_dataframe(self) -> pl.DataFrame:
        """Convert equity curve to Polars DataFrame."""
        if not self.equity_curve:
            return pl.DataFrame(schema={"date": pl.Date, "timestamp": pl.Datetime("us"), "equity": pl.Float64})
        return pl.DataFrame(self.equity_curve)

    def to_trades_dataframe(self) -> pl.DataFrame:
        """Convert trades to Polars DataFrame."""
        if not self.trades:
            return pl.DataFrame(schema={
                "symbol": pl.Utf8, "entry_date": pl.Date, "exit_date": pl.Date,
                "entry_timestamp": pl.Datetime("us"), "exit_timestamp": pl.Datetime("us"),
                "action": pl.Utf8, "quantity": pl.Float64, "entry_price": pl.Float64,
                "exit_price": pl.Float64, "pnl": pl.Float64, "pnl_pct": pl.Float64,
                "hold_period": pl.Int32, "slippage": pl.Float64, "commission": pl.Float64,
                "hold_minutes": pl.Int32, "exit_reason": pl.Utf8, "metadata": pl.Utf8,
            })
        rows = []
        for t in self.trades:
            rows.append({
                "symbol": t.symbol,
                "entry_date": t.entry_date,
                "exit_date": t.exit_date,
                "entry_timestamp": t.entry_timestamp,
                "exit_timestamp": t.exit_timestamp,
                "action": t.action,
                "quantity": t.quantity,
                "entry_price": t.entry_price,
                "exit_price": t.exit_price,
                "pnl": t.pnl,
                "pnl_pct": t.pnl_pct,
                "hold_period": t.hold_period,
                "slippage": t.slippage,
                "commission": t.commission,
                "exit_reason": t.exit_reason,
                "hold_minutes": t.hold_minutes,
                "metadata": json.dumps(t.metadata or {}, default=str, sort_keys=True),
            })
        return pl.DataFrame(rows)


class BaseEngine(ABC):
    """Abstract base class for all simulation engines."""

    def __init__(
        self,
        config: BacktestConfig,
        strategy: BaseStrategy,
        backtest_id: str = "default",
    ):
        self.config = config
        self.strategy = strategy
        self.backtest_id = backtest_id
        self._progress_callback: Optional[Callable[[float, str], None]] = None
        self._cancelled: bool = False

    def set_progress_callback(self, callback: Callable[[float, str], None]) -> None:
        """Set a callback for progress reporting."""
        self._progress_callback = callback

    def report_progress(self, progress: float, message: str = "") -> None:
        """Report current progress."""
        if self._progress_callback:
            self._progress_callback(progress, message)

    def cancel(self) -> None:
        """Request cancellation of the current run."""
        self._cancelled = True

    @abstractmethod
    def run(self, data: pl.DataFrame) -> BacktestResult:
        """Run the backtest simulation.

        Args:
            data: Polars DataFrame with OHLCV data for all symbols and dates.

        Returns:
            BacktestResult with all results.
        """
        ...
