"""Abstract data provider interface."""

from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Callable, Optional

import polars as pl

from engine.types import BarData


class DataProvider(ABC):
    """Abstract base class for market data providers."""

    @abstractmethod
    def load(
        self,
        symbols: list[str],
        start_date: date | datetime,
        end_date: date | datetime,
        frequency: str = "1d",
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> pl.DataFrame:
        """Load OHLCV data for the given symbols and date range.

        Returns a Polars DataFrame with columns:
        timestamp, session_date, date, symbol, open, high, low, close, volume, adj_close, adj_factor,
        dividend, split_factor
        """
        ...

    @abstractmethod
    def get_bar(self, symbol: str, dt: date | datetime, frequency: str = "1d") -> Optional[BarData]:
        """Get a single bar for a symbol at a date or timestamp."""
        ...

    @abstractmethod
    def get_symbols(self) -> list[str]:
        """Return list of available symbols."""
        ...

    @abstractmethod
    def get_date_range(self, symbol: str, frequency: str = "1d") -> tuple[date, date]:
        """Return the available date range for a symbol."""
        ...

    def get_universe(self, dt: date | datetime, symbols: Optional[list[str]] = None) -> set[str]:
        """Get the tradeable universe for a given date."""
        available = set(self.get_symbols())
        if symbols:
            return available.intersection(symbols)
        return available

    def validate_data(self, df: pl.DataFrame) -> list[str]:
        """Validate loaded data. Returns list of issues found."""
        issues = []

        if df.is_empty():
            issues.append("DataFrame is empty")
            return issues

        required_cols = {"date", "symbol", "open", "high", "low", "close", "volume"}
        missing = required_cols - set(df.columns)
        if missing:
            issues.append(f"Missing columns: {missing}")

        # Check for negative prices
        for col in ["open", "high", "low", "close"]:
            if col in df.columns:
                neg_count = df.filter(pl.col(col) < 0).height
                if neg_count > 0:
                    issues.append(f"{neg_count} negative values in {col}")

        # Check high >= low
        if "high" in df.columns and "low" in df.columns:
            invalid = df.filter(pl.col("high") < pl.col("low")).height
            if invalid > 0:
                issues.append(f"{invalid} bars where high < low")

        return issues
