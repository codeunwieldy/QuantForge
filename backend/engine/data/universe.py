"""Universe management for strategy evaluation."""

from datetime import date
from typing import Optional

import polars as pl


class UniverseManager:
    """Manages the tradeable universe of symbols over time.

    Handles dynamic universe construction including:
    - Static symbol lists
    - Date-dependent inclusion/exclusion
    - Minimum volume/price filters
    - Sector-based constraints
    """

    def __init__(
        self,
        symbols: list[str],
        min_price: float = 0.0,
        min_volume: int = 0,
        sectors: Optional[dict[str, str]] = None,
    ):
        self.symbols = set(s.upper() for s in symbols)
        self.min_price = min_price
        self.min_volume = min_volume
        self.sectors = sectors or {}
        self._exclusions: dict[str, list[tuple[date, date]]] = {}

    def add_exclusion(self, symbol: str, start_date: date, end_date: date) -> None:
        """Exclude a symbol from the universe for a date range."""
        symbol = symbol.upper()
        if symbol not in self._exclusions:
            self._exclusions[symbol] = []
        self._exclusions[symbol].append((start_date, end_date))

    def is_excluded(self, symbol: str, dt: date) -> bool:
        """Check if a symbol is excluded on a given date."""
        exclusions = self._exclusions.get(symbol.upper(), [])
        return any(start <= dt <= end for start, end in exclusions)

    def get_universe(self, dt: date, market_data: Optional[pl.DataFrame] = None) -> set[str]:
        """Get the tradeable universe for a given date.

        If market_data is provided, applies price and volume filters.
        """
        universe = set()

        for symbol in self.symbols:
            if self.is_excluded(symbol, dt):
                continue
            universe.add(symbol)

        if market_data is not None and not market_data.is_empty():
            # Apply price filter
            if self.min_price > 0:
                day_data = market_data.filter(pl.col("date") == dt)
                if not day_data.is_empty():
                    valid_symbols = set(
                        day_data.filter(pl.col("close") >= self.min_price)["symbol"].to_list()
                    )
                    universe = universe.intersection(valid_symbols)

            # Apply volume filter
            if self.min_volume > 0:
                day_data = market_data.filter(pl.col("date") == dt)
                if not day_data.is_empty():
                    valid_symbols = set(
                        day_data.filter(pl.col("volume") >= self.min_volume)["symbol"].to_list()
                    )
                    universe = universe.intersection(valid_symbols)

        return universe

    def get_sector(self, symbol: str) -> Optional[str]:
        """Get the sector for a symbol."""
        return self.sectors.get(symbol.upper())

    def get_symbols_by_sector(self, sector: str) -> set[str]:
        """Get all symbols in a sector."""
        return {s for s, sec in self.sectors.items() if sec == sector}

    def get_sector_weights(self, positions: dict[str, float]) -> dict[str, float]:
        """Compute sector weight allocation from current positions."""
        sector_weights: dict[str, float] = {}
        total = sum(abs(v) for v in positions.values())
        if total == 0:
            return {}

        for symbol, weight in positions.items():
            sector = self.get_sector(symbol)
            if sector:
                sector_weights[sector] = sector_weights.get(sector, 0.0) + abs(weight) / total

        return sector_weights
