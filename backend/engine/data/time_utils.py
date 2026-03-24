"""Helpers for normalizing market data timestamps and session dates."""

from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import polars as pl

MARKET_TIMEZONE = "America/New_York"
MARKET_TZ = ZoneInfo(MARKET_TIMEZONE)


def ensure_market_datetime(value: date | datetime | str, end_of_day: bool = False) -> datetime:
    """Coerce a date-like value into a timezone-aware market datetime."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            value = date.fromisoformat(value)

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=MARKET_TZ)
        return value.astimezone(MARKET_TZ)

    boundary = time(23, 59, 59) if end_of_day else time(0, 0)
    return datetime.combine(value, boundary, tzinfo=MARKET_TZ)


def session_date(value: date | datetime | str) -> date:
    """Extract the trading session date from a date-like value."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return ensure_market_datetime(value).date()


def get_time_column(df: pl.DataFrame) -> str:
    """Return the canonical temporal column for a market-data frame."""
    return "timestamp" if "timestamp" in df.columns else "date"


def sort_market_data(df: pl.DataFrame) -> pl.DataFrame:
    """Sort market data by its canonical temporal column and symbol."""
    time_col = get_time_column(df)
    if "symbol" in df.columns:
        return df.sort([time_col, "symbol"])
    return df.sort(time_col)


def normalize_market_dataframe(df: pl.DataFrame) -> pl.DataFrame:
    """Ensure market data has canonical timestamp/date/session_date columns."""
    normalized = df

    if "timestamp" in normalized.columns and normalized["timestamp"].dtype == pl.Utf8:
        normalized = normalized.with_columns(
            pl.col("timestamp").str.to_datetime(strict=False).alias("timestamp")
        )

    if "date" in normalized.columns and normalized["date"].dtype == pl.Utf8:
        normalized = normalized.with_columns(
            pl.col("date").str.to_datetime(strict=False).alias("date")
        )

    if "timestamp" not in normalized.columns:
        if "date" in normalized.columns:
            if normalized["date"].dtype == pl.Date:
                normalized = normalized.with_columns(
                    pl.col("date")
                    .cast(pl.Datetime)
                    .dt.replace_time_zone(MARKET_TIMEZONE)
                    .alias("timestamp")
                )
            else:
                date_dtype = normalized["date"].dtype
                normalized = normalized.with_columns(
                    (
                        pl.col("date").dt.convert_time_zone(MARKET_TIMEZONE)
                        if getattr(date_dtype, "time_zone", None)
                        else pl.col("date").dt.replace_time_zone(MARKET_TIMEZONE)
                    ).alias("timestamp")
                )
        else:
            raise ValueError("Market data must include either 'date' or 'timestamp'")
    else:
        ts_dtype = normalized["timestamp"].dtype
        if getattr(ts_dtype, "time_zone", None):
            normalized = normalized.with_columns(
                pl.col("timestamp").dt.convert_time_zone(MARKET_TIMEZONE).alias("timestamp")
            )
        else:
            normalized = normalized.with_columns(
                pl.col("timestamp").dt.replace_time_zone(MARKET_TIMEZONE).alias("timestamp")
            )

    normalized = normalized.with_columns(
        pl.col("timestamp").dt.date().alias("session_date"),
        pl.col("timestamp").dt.date().alias("date"),
    )

    return sort_market_data(normalized)
