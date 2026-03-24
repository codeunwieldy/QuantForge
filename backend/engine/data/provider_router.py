"""Provider factory for local parquet storage and external sync adapters."""

from __future__ import annotations

from app.config import get_settings
from engine.data.parquet_provider import ParquetDataProvider
from engine.data.polygon_provider import PolygonDataProvider


class ProviderRouter:
    """Resolve the configured market data provider."""

    def __init__(self):
        self.settings = get_settings()
        self._local_provider = ParquetDataProvider(self.settings.market_data_dir)

    @property
    def local(self) -> ParquetDataProvider:
        return self._local_provider

    def for_name(self, provider_name: str):
        provider = (provider_name or "local").lower()
        if provider == "polygon":
            return PolygonDataProvider(
                api_key=self.settings.polygon_api_key or "",
                base_url=self.settings.polygon_base_url,
            )
        return self._local_provider
