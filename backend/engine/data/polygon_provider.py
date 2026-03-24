"""Polygon market data provider used for intraday sync workflows."""

from __future__ import annotations

from datetime import date, datetime
import time
from typing import Callable, Optional
from zoneinfo import ZoneInfo

import httpx
import polars as pl

from engine.data.provider import DataProvider
from engine.types import BarData

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")


def _parse_frequency(frequency: str) -> tuple[int, str]:
    if frequency.endswith("m"):
        return int(frequency[:-1]), "minute"
    if frequency.endswith("h"):
        return int(frequency[:-1]), "hour"
    if frequency.endswith("d"):
        return int(frequency[:-1]), "day"
    raise ValueError(f"Unsupported Polygon frequency: {frequency}")


class PolygonDataProvider(DataProvider):
    """Load OHLCV bars from Polygon's aggregates API."""

    def __init__(self, api_key: str, base_url: str = "https://api.polygon.io", max_retries: int = 2):
        if not api_key:
            raise ValueError("POLYGON_API_KEY is not configured")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries

    def load(
        self,
        symbols: list[str],
        start_date: date | datetime,
        end_date: date | datetime,
        frequency: str = "1d",
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> pl.DataFrame:
        frames = []
        total_symbols = max(len(symbols), 1)
        for index, symbol in enumerate(symbols):
            symbol_label = symbol.upper()
            symbol_progress = index / total_symbols
            if progress_callback:
                progress_callback(
                    symbol_progress,
                    f"Fetching {frequency} market data from Massive for {symbol_label} ({index + 1}/{len(symbols)})...",
                )
            frame = self._fetch_symbol(
                symbol,
                start_date,
                end_date,
                frequency,
                status_callback=(
                    lambda message, idx=index: progress_callback(
                        idx / total_symbols,
                        message,
                    )
                    if progress_callback
                    else None
                ),
            )
            if frame is not None and not frame.is_empty():
                frames.append(frame)
            if progress_callback:
                progress_callback(
                    (index + 1) / total_symbols,
                    f"Fetched {index + 1}/{len(symbols)} symbols from Massive...",
                )
        if not frames:
            return pl.DataFrame()
        return pl.concat(frames).sort(["timestamp", "symbol"])

    def get_bar(self, symbol: str, dt: date | datetime, frequency: str = "1d") -> Optional[BarData]:
        df = self.load([symbol], dt, dt, frequency)
        if df.is_empty():
            return None
        row = df.row(0, named=True)
        return BarData(
            timestamp=row["timestamp"],
            session_date=row["session_date"],
            symbol=row["symbol"],
            open=row["open"],
            high=row["high"],
            low=row["low"],
            close=row["close"],
            volume=int(row["volume"]),
            adj_close=row.get("adj_close"),
            adj_factor=row.get("adj_factor", 1.0),
            dividend=row.get("dividend", 0.0),
            split_factor=row.get("split_factor", 1.0),
        )

    def get_symbols(self) -> list[str]:
        raise NotImplementedError("Polygon symbol discovery is not exposed through this provider")

    def get_date_range(self, symbol: str) -> tuple[date, date]:
        raise NotImplementedError("Polygon date-range discovery is not exposed through this provider")

    def _fetch_symbol(
        self,
        symbol: str,
        start_date: date | datetime,
        end_date: date | datetime,
        frequency: str,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> Optional[pl.DataFrame]:
        multiplier, timespan = _parse_frequency(frequency)
        start_bound = self._normalize_bound(start_date, is_end=False)
        end_bound = self._normalize_bound(end_date, is_end=True)
        start_token = self._format_request_bound(start_bound)
        end_token = self._format_request_bound(end_bound)
        url = f"{self.base_url}/v2/aggs/ticker/{symbol.upper()}/range/{multiplier}/{timespan}/{start_token}/{end_token}"

        with httpx.Client(timeout=30.0) as client:
            payload = self._request_payload(
                client,
                url,
                params={
                    "adjusted": "true",
                    "sort": "asc",
                    "limit": 50000,
                    "apiKey": self.api_key,
                },
                rate_limit_callback=(
                    lambda delay_seconds, attempt: status_callback(
                        f"Massive rate limit while loading {symbol.upper()}. Retrying in {int(delay_seconds)}s..."
                    )
                    if status_callback
                    else None
                ),
            )

        results = payload.get("results", [])
        if not results:
            return None

        rows = []
        for item in results:
            timestamp = datetime.fromtimestamp(item["t"] / 1000, tz=UTC).astimezone(ET).replace(tzinfo=None)
            rows.append(
                {
                    "timestamp": timestamp,
                    "session_date": timestamp.date(),
                    "date": timestamp.date(),
                    "symbol": symbol.upper(),
                    "open": float(item["o"]),
                    "high": float(item["h"]),
                    "low": float(item["l"]),
                    "close": float(item["c"]),
                    "volume": int(item.get("v", 0)),
                    "adj_close": float(item["c"]),
                    "adj_factor": 1.0,
                    "dividend": 0.0,
                    "split_factor": 1.0,
                }
            )

        frame = pl.DataFrame(rows)
        if isinstance(start_date, datetime) or isinstance(end_date, datetime):
            frame = frame.filter(
                (pl.col("timestamp") >= start_bound.replace(tzinfo=None))
                & (pl.col("timestamp") <= end_bound.replace(tzinfo=None))
            )

        return frame

    def _request_payload(
        self,
        client: httpx.Client,
        url: str,
        params: dict[str, object],
        rate_limit_callback: Optional[Callable[[float, int], None]] = None,
    ) -> dict:
        """Fetch JSON payload with provider-aware retry/backoff."""
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            response = client.get(url, params=params)

            if response.status_code == 429 and attempt < self.max_retries:
                delay_seconds = self._retry_delay_seconds(response, attempt)
                if rate_limit_callback:
                    rate_limit_callback(delay_seconds, attempt)
                time.sleep(delay_seconds)
                continue

            if response.status_code >= 400:
                last_error = self._build_http_error(response)
                if response.status_code >= 500 and attempt < self.max_retries:
                    time.sleep(min(2 ** attempt, 5))
                    continue
                raise last_error

            return response.json()

        if last_error is not None:
            raise last_error
        raise RuntimeError("Provider request failed without a response")

    @staticmethod
    def _retry_delay_seconds(response: httpx.Response, attempt: int) -> float:
        """Honor Retry-After when provided, otherwise back off conservatively for minute-rate limits."""
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return max(float(retry_after), 1.0)
            except ValueError:
                pass
        return 60.0 if attempt == 0 else 75.0

    @staticmethod
    def _build_http_error(response: httpx.Response) -> Exception:
        """Return a descriptive error for provider HTTP failures."""
        try:
            payload = response.json()
        except ValueError:
            payload = {}

        message = payload.get("message") or payload.get("error") or response.text or "Provider request failed"
        request = response.request
        return httpx.HTTPStatusError(
            f"{response.status_code} {message}",
            request=request,
            response=response,
        )

    @staticmethod
    def _normalize_bound(value: date | datetime, is_end: bool) -> datetime:
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=ET)
            return value.astimezone(ET)
        market_time = datetime.max.time() if is_end else datetime.min.time()
        return datetime.combine(value, market_time, tzinfo=ET)

    @staticmethod
    def _format_request_bound(value: date | datetime) -> str:
        if isinstance(value, datetime):
            utc_value = value.astimezone(UTC)
            return str(int(utc_value.timestamp() * 1000))
        return value.isoformat()
