"""Parquet-based data provider for market data."""

from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

import polars as pl

from engine.data.provider import DataProvider
from engine.data.time_utils import ensure_market_datetime, normalize_market_dataframe
from engine.types import BarData


class ParquetDataProvider(DataProvider):
    """Loads market data from Parquet files organized by symbol/frequency."""

    def __init__(self, data_dir: str = "./data/market"):
        self.data_dir = Path(data_dir)
        self._cache: dict[str, pl.DataFrame] = {}

    def _get_file_path(self, symbol: str, frequency: str = "1d") -> Path:
        """Get the Parquet file path for a symbol."""
        return self.data_dir / symbol.upper() / frequency / "data.parquet"

    def _normalize_frame(self, df: pl.DataFrame, symbol: str, frequency: str) -> pl.DataFrame:
        """Normalize stored data into a timestamp-aware schema."""
        if "timestamp" not in df.columns and "Timestamp" in df.columns:
            df = df.rename({"Timestamp": "timestamp"})

        if "date" not in df.columns and "Date" in df.columns:
            df = df.rename({"Date": "date"})

        if "symbol" not in df.columns:
            df = df.with_columns(pl.lit(symbol.upper()).alias("symbol"))

        for col, default_val in [
            ("adj_close", None),
            ("adj_factor", 1.0),
            ("dividend", 0.0),
            ("split_factor", 1.0),
        ]:
            if col not in df.columns:
                if default_val is None:
                    df = df.with_columns(pl.col("close").alias(col))
                else:
                    df = df.with_columns(pl.lit(default_val).alias(col))

        return normalize_market_dataframe(df)

    def _load_symbol(self, symbol: str, frequency: str = "1d") -> Optional[pl.DataFrame]:
        """Load data for a single symbol from Parquet."""
        cache_key = f"{symbol}_{frequency}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        file_path = self._get_file_path(symbol, frequency)
        if not file_path.exists():
            return None

        df = pl.read_parquet(str(file_path))

        df = self._normalize_frame(df, symbol, frequency)
        self._cache[cache_key] = df
        return df

    def load(
        self,
        symbols: list[str],
        start_date: date | datetime,
        end_date: date | datetime,
        frequency: str = "1d",
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> pl.DataFrame:
        """Load OHLCV data for multiple symbols within a date range."""
        frames = []
        start_is_datetime = isinstance(start_date, datetime)
        end_is_datetime = isinstance(end_date, datetime)
        start_ts = ensure_market_datetime(start_date)
        end_ts = ensure_market_datetime(end_date, end_of_day=True)
        start_session = start_date.date() if start_is_datetime else start_date
        end_session = end_date.date() if end_is_datetime else end_date

        total_symbols = max(len(symbols), 1)
        for index, symbol in enumerate(symbols):
            df = self._load_symbol(symbol, frequency)
            if df is not None:
                if frequency == "1d" and not (start_is_datetime or end_is_datetime):
                    filtered = df.filter(
                        (pl.col("session_date") >= start_session) & (pl.col("session_date") <= end_session)
                    )
                else:
                    filtered = df.filter(
                        (pl.col("timestamp") >= start_ts) & (pl.col("timestamp") <= end_ts)
                    )
                if not filtered.is_empty():
                    frames.append(filtered)
            if progress_callback:
                progress_callback(
                    (index + 1) / total_symbols,
                    f"Loaded cached market data for {index + 1}/{len(symbols)} symbols...",
                )

        if not frames:
            return pl.DataFrame(schema={
                "timestamp": pl.Datetime(time_zone="America/New_York"),
                "session_date": pl.Date,
                "date": pl.Date,
                "symbol": pl.Utf8,
                "open": pl.Float64,
                "high": pl.Float64,
                "low": pl.Float64,
                "close": pl.Float64,
                "volume": pl.Int64,
                "adj_close": pl.Float64,
                "adj_factor": pl.Float64,
                "dividend": pl.Float64,
                "split_factor": pl.Float64,
            })

        return pl.concat(frames).sort(["timestamp", "symbol"])

    def get_bar(self, symbol: str, dt: date | datetime, frequency: str = "1d") -> Optional[BarData]:
        """Get a single bar for a symbol on a date or timestamp."""
        df = self._load_symbol(symbol, frequency)
        if df is None:
            return None

        if isinstance(dt, datetime):
            row = df.filter(pl.col("timestamp") == dt)
        else:
            row = df.filter(pl.col("session_date") == dt)
        if row.is_empty():
            return None

        r = row.row(0, named=True)
        return BarData(
            timestamp=r["timestamp"],
            session_date=r["session_date"],
            symbol=r["symbol"],
            open=r["open"],
            high=r["high"],
            low=r["low"],
            close=r["close"],
            volume=int(r["volume"]),
            adj_close=r.get("adj_close"),
            adj_factor=r.get("adj_factor", 1.0),
            dividend=r.get("dividend", 0.0),
            split_factor=r.get("split_factor", 1.0),
        )

    def get_symbols(self) -> list[str]:
        """List all available symbols."""
        if not self.data_dir.exists():
            return []
        return sorted([
            d.name for d in self.data_dir.iterdir()
            if d.is_dir() and not d.name.startswith(".")
        ])

    def get_date_range(self, symbol: str, frequency: str = "1d") -> tuple[date, date]:
        """Get the available date range for a symbol."""
        df = self._load_symbol(symbol, frequency)
        if df is None or df.is_empty():
            raise ValueError(f"No data available for {symbol}")
        dates = df["session_date"]
        return dates.min(), dates.max()

    def clear_cache(self) -> None:
        """Clear the data cache."""
        self._cache.clear()

    def save_symbol_data(self, symbol: str, df: pl.DataFrame, frequency: str = "1d") -> None:
        """Save data for a symbol to Parquet."""
        file_path = self._get_file_path(symbol, frequency)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        normalized = self._normalize_frame(df, symbol, frequency)
        existing = self._load_symbol(symbol, frequency)
        if existing is not None and not existing.is_empty():
            normalized = (
                pl.concat([existing, normalized], how="diagonal_relaxed")
                .unique(subset=["timestamp"], keep="last")
                .sort("timestamp")
            )
        normalized.write_parquet(str(file_path), compression="zstd")
        # Invalidate cache
        cache_key = f"{symbol}_{frequency}"
        self._cache.pop(cache_key, None)
