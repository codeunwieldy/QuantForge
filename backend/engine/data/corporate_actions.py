"""Corporate actions handling for dividends and splits."""

from dataclasses import dataclass
from datetime import date
from typing import Optional

import polars as pl


@dataclass
class CorporateAction:
    """A corporate action event (dividend or split)."""
    symbol: str
    date: date
    action_type: str  # "dividend" or "split"
    value: float  # dividend per share or split ratio


class CorporateActionsHandler:
    """Handles corporate actions adjustments for market data."""

    def __init__(self):
        self._actions: dict[str, list[CorporateAction]] = {}

    def add_action(self, action: CorporateAction) -> None:
        """Register a corporate action."""
        if action.symbol not in self._actions:
            self._actions[action.symbol] = []
        self._actions[action.symbol].append(action)

    def get_actions(
        self,
        symbol: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> list[CorporateAction]:
        """Get corporate actions for a symbol within a date range."""
        actions = self._actions.get(symbol, [])
        if start_date:
            actions = [a for a in actions if a.date >= start_date]
        if end_date:
            actions = [a for a in actions if a.date <= end_date]
        return sorted(actions, key=lambda a: a.date)

    def adjust_for_splits(self, df: pl.DataFrame) -> pl.DataFrame:
        """Adjust OHLCV data for stock splits using the split_factor column."""
        if "split_factor" not in df.columns:
            return df

        # Compute cumulative split factor (reverse chronological)
        # Each row's prices should be divided by the cumulative product of future splits
        symbols = df["symbol"].unique().to_list()
        adjusted_frames = []

        for symbol in symbols:
            symbol_df = df.filter(pl.col("symbol") == symbol).sort("date")

            # Compute reverse cumulative product of split factors
            split_factors = symbol_df["split_factor"].to_list()
            cum_factor = 1.0
            cum_factors = []
            for sf in reversed(split_factors):
                cum_factor *= sf
                cum_factors.append(cum_factor)
            cum_factors.reverse()

            # Normalize so the latest factor is 1.0
            latest = cum_factors[-1] if cum_factors else 1.0
            cum_factors = [f / latest for f in cum_factors]

            symbol_df = symbol_df.with_columns(
                pl.Series("_cum_split", cum_factors)
            )

            # Adjust prices
            for col in ["open", "high", "low", "close"]:
                symbol_df = symbol_df.with_columns(
                    (pl.col(col) * pl.col("_cum_split")).alias(col)
                )

            # Adjust volume inversely
            symbol_df = symbol_df.with_columns(
                (pl.col("volume") / pl.col("_cum_split")).cast(pl.Int64).alias("volume")
            )

            symbol_df = symbol_df.drop("_cum_split")
            adjusted_frames.append(symbol_df)

        if not adjusted_frames:
            return df
        return pl.concat(adjusted_frames).sort(["date", "symbol"])

    def adjust_for_dividends(self, df: pl.DataFrame) -> pl.DataFrame:
        """Adjust closing prices for dividends to compute total return."""
        if "dividend" not in df.columns:
            return df

        symbols = df["symbol"].unique().to_list()
        adjusted_frames = []

        for symbol in symbols:
            symbol_df = df.filter(pl.col("symbol") == symbol).sort("date")

            # Compute adjustment factor: product of (1 - div/close) for all future divs
            closes = symbol_df["close"].to_list()
            dividends = symbol_df["dividend"].to_list()

            adj_factors = []
            cum_adj = 1.0
            for i in range(len(closes) - 1, -1, -1):
                if closes[i] > 0 and dividends[i] > 0:
                    cum_adj *= (1 - dividends[i] / closes[i])
                adj_factors.append(cum_adj)
            adj_factors.reverse()

            # Normalize
            latest = adj_factors[-1] if adj_factors else 1.0
            adj_factors = [f / latest for f in adj_factors]

            symbol_df = symbol_df.with_columns(
                (pl.col("close") * pl.Series(adj_factors)).alias("adj_close")
            )
            symbol_df = symbol_df.with_columns(
                pl.Series("adj_factor", adj_factors)
            )

            adjusted_frames.append(symbol_df)

        if not adjusted_frames:
            return df
        return pl.concat(adjusted_frames).sort(["date", "symbol"])

    def load_from_dataframe(self, df: pl.DataFrame) -> None:
        """Extract corporate actions from a market data DataFrame."""
        if "dividend" in df.columns:
            div_rows = df.filter(pl.col("dividend") > 0)
            for row in div_rows.iter_rows(named=True):
                self.add_action(CorporateAction(
                    symbol=row["symbol"],
                    date=row["date"],
                    action_type="dividend",
                    value=row["dividend"],
                ))

        if "split_factor" in df.columns:
            split_rows = df.filter(pl.col("split_factor") != 1.0)
            for row in split_rows.iter_rows(named=True):
                self.add_action(CorporateAction(
                    symbol=row["symbol"],
                    date=row["date"],
                    action_type="split",
                    value=row["split_factor"],
                ))
