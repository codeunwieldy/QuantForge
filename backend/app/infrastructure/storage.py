"""File storage utilities for Parquet data and results."""

import json
import os
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq

from app.config import get_settings
from app.core.exceptions import StorageError


class StorageManager:
    """Manages file storage for market data, results, and snapshots."""

    def __init__(self):
        self.settings = get_settings()
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        """Ensure all required directories exist."""
        for dir_path in [
            self.settings.data_dir,
            self.settings.market_data_dir,
            self.settings.results_dir,
            self.settings.snapshots_dir,
            self.settings.universes_dir,
        ]:
            os.makedirs(dir_path, exist_ok=True)

    def get_market_data_path(self, symbol: str, frequency: str = "1d") -> Path:
        """Get path to market data Parquet file for a symbol."""
        return Path(self.settings.market_data_dir) / symbol.upper() / frequency / "data.parquet"

    def get_results_dir(self, backtest_id: str) -> Path:
        """Get results directory for a backtest."""
        path = Path(self.settings.results_dir) / backtest_id
        os.makedirs(path, exist_ok=True)
        return path

    def get_snapshot_path(self, snapshot_id: str) -> Path:
        """Get path for a data snapshot."""
        return Path(self.settings.snapshots_dir) / f"{snapshot_id}.parquet"

    def get_universe_manifest_path(self) -> Path:
        """Get the manifest path for uploaded universe snapshots."""
        return Path(self.settings.universes_dir) / "manifest.json"

    def get_universe_snapshot_path(self, universe_name: str, effective_date: str) -> Path:
        """Get the file path for a resolved universe snapshot."""
        safe_name = self._sanitize_path_segment(universe_name.lower())
        safe_date = self._sanitize_path_segment(effective_date)
        return Path(self.settings.universes_dir) / safe_name / f"{safe_date}.json"

    def get_results_explanations_path(self, backtest_id: str) -> Path:
        """Get path for cached AI explanations for a backtest."""
        return self.get_results_dir(backtest_id) / "explanations.json"

    def get_explanation_cache_path(self, backtest_id: str, date_str: str, symbol: str) -> Path:
        """Get path for a cached explanation payload."""
        safe_date = self._sanitize_path_segment(date_str)
        safe_symbol = self._sanitize_path_segment(symbol.upper())
        return self.get_results_dir(backtest_id) / "explanations" / f"{safe_date}__{safe_symbol}.json"

    def write_parquet(self, df: pl.DataFrame, path: Path) -> int:
        """Write a Polars DataFrame to Parquet. Returns bytes written."""
        os.makedirs(path.parent, exist_ok=True)
        df.write_parquet(str(path), compression="zstd")
        return os.path.getsize(path)

    def read_parquet(self, path: Path) -> pl.DataFrame:
        """Read a Parquet file into a Polars DataFrame."""
        if not path.exists():
            raise StorageError(f"Parquet file not found: {path}")
        return pl.read_parquet(str(path))

    def read_parquet_pandas(self, path: Path) -> pd.DataFrame:
        """Read a Parquet file into a Pandas DataFrame."""
        if not path.exists():
            raise StorageError(f"Parquet file not found: {path}")
        return pd.read_parquet(str(path))

    def write_json(self, payload: Any, path: Path) -> None:
        """Write JSON payload to disk."""
        os.makedirs(path.parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)

    def read_json(self, path: Path) -> Any:
        """Read a JSON payload from disk."""
        if not path.exists():
            raise StorageError(f"JSON file not found: {path}")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def write_results(
        self,
        backtest_id: str,
        traces_df: Optional[pl.DataFrame] = None,
        portfolio_df: Optional[pl.DataFrame] = None,
        trades_df: Optional[pl.DataFrame] = None,
        metrics: Optional[dict[str, Any]] = None,
    ) -> Path:
        """Write all backtest results to the results directory."""
        results_dir = self.get_results_dir(backtest_id)

        if traces_df is not None:
            self.write_parquet(traces_df, results_dir / "traces.parquet")

        if portfolio_df is not None:
            self.write_parquet(portfolio_df, results_dir / "portfolio.parquet")

        if trades_df is not None:
            self.write_parquet(trades_df, results_dir / "trades.parquet")

        if metrics is not None:
            self.write_json(metrics, results_dir / "metrics.json")

        return results_dir

    def write_cached_explanation(
        self,
        backtest_id: str,
        date_str: str,
        symbol: str,
        payload: dict[str, Any],
    ) -> Path:
        """Persist a generated explanation so repeat views do not re-hit the LLM."""
        cache_path = self.get_explanation_cache_path(backtest_id, date_str, symbol)
        os.makedirs(cache_path.parent, exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        return cache_path

    def read_cached_explanation(
        self,
        backtest_id: str,
        date_str: str,
        symbol: str,
    ) -> dict[str, Any]:
        """Read a cached explanation payload."""
        cache_path = self.get_explanation_cache_path(backtest_id, date_str, symbol)
        if not cache_path.exists():
            raise StorageError(
                f"Explanation cache not found for {symbol} on {date_str} in backtest {backtest_id}"
            )
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)

    def read_results_metrics(self, backtest_id: str) -> dict[str, Any]:
        """Read metrics JSON for a backtest."""
        return self.read_json(self.get_results_dir(backtest_id) / "metrics.json")

    def read_results_portfolio(self, backtest_id: str) -> pl.DataFrame:
        """Read portfolio time series for a backtest."""
        return self.read_parquet(self.get_results_dir(backtest_id) / "portfolio.parquet")

    def read_results_trades(self, backtest_id: str) -> pl.DataFrame:
        """Read trades for a backtest."""
        return self.read_parquet(self.get_results_dir(backtest_id) / "trades.parquet")

    def read_results_traces(self, backtest_id: str) -> pl.DataFrame:
        """Read decision traces for a backtest."""
        return self.read_parquet(self.get_results_dir(backtest_id) / "traces.parquet")

    def read_results_explanations(self, backtest_id: str) -> dict[str, Any]:
        """Read cached AI explanations for a backtest."""
        path = self.get_results_explanations_path(backtest_id)
        if not path.exists():
            return {"version": 0, "items": {}}
        return self.read_json(path)

    def write_results_explanations(self, backtest_id: str, payload: dict[str, Any]) -> None:
        """Persist cached AI explanations for a backtest."""
        self.write_json(payload, self.get_results_explanations_path(backtest_id))

    def delete_results(self, backtest_id: str) -> None:
        """Delete all results for a backtest."""
        import shutil
        results_dir = self.get_results_dir(backtest_id)
        if results_dir.exists():
            shutil.rmtree(results_dir)

    def list_market_symbols(self) -> list[str]:
        """List all available market data symbols."""
        market_dir = Path(self.settings.market_data_dir)
        if not market_dir.exists():
            return []
        return sorted([d.name for d in market_dir.iterdir() if d.is_dir()])

    def get_file_size(self, path: Path) -> int:
        """Get file size in bytes."""
        if path.exists():
            return os.path.getsize(path)
        return 0

    def _sanitize_path_segment(self, value: str) -> str:
        """Keep cached filenames deterministic and filesystem-safe."""
        return "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)


_storage: Optional[StorageManager] = None


def get_storage() -> StorageManager:
    """Get the singleton StorageManager instance."""
    global _storage
    if _storage is None:
        _storage = StorageManager()
    return _storage
