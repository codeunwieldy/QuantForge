"""Data management service."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

import polars as pl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.exceptions import DataError, NotFoundError
from app.infrastructure.storage import get_storage
from app.models.data_snapshot import DataSnapshot
from app.services.universe_service import UniverseService
from engine.data.parquet_provider import ParquetDataProvider
from engine.data.provider_router import ProviderRouter


class DataService:
    """Service for managing market data and snapshots."""

    def __init__(self):
        self.settings = get_settings()
        self.storage = get_storage()
        self.provider = ParquetDataProvider(self.settings.market_data_dir)
        self.provider_router = ProviderRouter()
        self.universe_service = UniverseService()

    def list_symbols(self) -> list[str]:
        """List all available market data symbols."""
        return self.provider.get_symbols()

    def get_symbol_info(self, symbol: str, frequency: str = "1d") -> dict[str, Any]:
        """Get information about a market data symbol."""
        try:
            start, end = self.provider.get_date_range(symbol, frequency)
            path = self.storage.get_market_data_path(symbol, frequency)
            size = self.storage.get_file_size(path)

            return {
                "symbol": symbol.upper(),
                "start_date": str(start),
                "end_date": str(end),
                "file_size_bytes": size,
                "frequency": frequency,
            }
        except Exception:
            raise NotFoundError(f"No data available for {symbol}")

    def load_ohlcv(
        self,
        symbols: list[str],
        start_date: date | datetime,
        end_date: date | datetime,
        frequency: str = "1d",
    ) -> pl.DataFrame:
        """Load OHLCV data for symbols within a date range."""
        data = self.provider.load(symbols, start_date, end_date, frequency)
        if data.is_empty():
            raise DataError(f"No data found for symbols {symbols} between {start_date} and {end_date}")
        return data

    async def create_snapshot(
        self,
        user_id: UUID,
        name: str,
        symbols: list[str],
        start_date: date,
        end_date: date,
        frequency: str,
        session: AsyncSession,
    ) -> DataSnapshot:
        """Create a data snapshot by consolidating market data."""
        data = self.provider.load(symbols, start_date, end_date, frequency)

        if data.is_empty():
            raise DataError(f"No data found for the specified symbols and date range")

        snapshot = DataSnapshot(
            user_id=user_id,
            name=name,
            symbols=symbols,
            start_date=start_date,
            end_date=end_date,
            frequency=frequency,
            row_count=len(data),
        )

        session.add(snapshot)
        await session.flush()

        # Write parquet
        snapshot_path = self.storage.get_snapshot_path(str(snapshot.id))
        size = self.storage.write_parquet(data, snapshot_path)

        snapshot.parquet_path = str(snapshot_path)
        snapshot.size_bytes = size

        return snapshot

    async def get_snapshot(self, snapshot_id: UUID, session: AsyncSession) -> DataSnapshot:
        """Get a data snapshot by ID."""
        result = await session.execute(
            select(DataSnapshot).where(DataSnapshot.id == snapshot_id)
        )
        snapshot = result.scalar_one_or_none()
        if snapshot is None:
            raise NotFoundError(f"Snapshot {snapshot_id} not found")
        return snapshot

    async def list_snapshots(
        self,
        user_id: UUID,
        session: AsyncSession,
    ) -> list[DataSnapshot]:
        """List all snapshots for a user."""
        result = await session.execute(
            select(DataSnapshot)
            .where(DataSnapshot.user_id == user_id)
            .order_by(DataSnapshot.created_at.desc())
        )
        return list(result.scalars().all())

    def upload_market_data(
        self,
        symbol: str,
        df: pl.DataFrame,
        frequency: str = "1d",
    ) -> dict[str, Any]:
        """Upload market data for a symbol."""
        required_cols = {"timestamp", "open", "high", "low", "close", "volume"} if "timestamp" in df.columns else {
            "date",
            "open",
            "high",
            "low",
            "close",
            "volume",
        }
        missing = required_cols - set(df.columns)
        if missing:
            raise DataError(f"Missing required columns: {missing}")

        self.provider.save_symbol_data(symbol, df, frequency)

        return {
            "symbol": symbol.upper(),
            "rows": len(df),
            "frequency": frequency,
        }

    async def sync_market_data(
        self,
        provider_name: str,
        symbols: list[str],
        start: date | datetime,
        end: date | datetime,
        frequency: str,
    ) -> dict[str, Any]:
        """Fetch and persist market data from an external provider."""
        adapter = self.provider_router.for_name(provider_name)
        ingested: list[dict[str, Any]] = []

        for symbol in symbols:
            df = adapter.load([symbol], start, end, frequency)
            if df.is_empty():
                continue
            self.provider.save_symbol_data(symbol, df, frequency)
            ingested.append({
                "symbol": symbol.upper(),
                "rows": len(df),
                "frequency": frequency,
            })

        if not ingested:
            raise DataError(f"No data returned from {provider_name} for {', '.join(symbols)}")

        return {
            "provider": provider_name,
            "frequency": frequency,
            "symbols": ingested,
        }

    def collect_universe_symbols(
        self,
        universe_name: str,
        start: date | datetime,
        end: date | datetime,
    ) -> list[str]:
        """Resolve the union of symbols required for a universe-backed sync window."""
        start_date = start.date() if isinstance(start, datetime) else start
        end_date = end.date() if isinstance(end, datetime) else end
        return self.universe_service.collect_symbols_for_range(universe_name, start_date, end_date)

    def get_provider_status(self) -> dict[str, Any]:
        """Report provider readiness for the data management UI."""
        return {
            "polygon": {
                "configured": bool(self.settings.polygon_api_key),
                "base_url": self.settings.polygon_base_url,
            },
        }

    def list_universes(self) -> list[dict[str, Any]]:
        """List available effective-dated universes."""
        return self.universe_service.list_universes()

    def upload_universe_csv(
        self,
        universe_name: str,
        csv_bytes: bytes,
        effective_date: date | None = None,
    ) -> dict[str, Any]:
        """Upload a universe membership CSV."""
        return self.universe_service.upload_csv(
            universe_name=universe_name,
            csv_bytes=csv_bytes,
            default_effective_date=effective_date,
        )
