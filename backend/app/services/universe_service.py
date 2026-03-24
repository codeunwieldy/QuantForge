"""Universe snapshot management for cross-sectional intraday backtests."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.core.exceptions import DataError, NotFoundError
from app.infrastructure.storage import get_storage

SEEDED_NASDAQ_100 = [
    "AAPL", "ABNB", "ADBE", "ADI", "ADP", "ADSK", "AEP", "AMAT", "AMD", "AMGN",
    "AMZN", "ANSS", "APP", "ARM", "ASML", "AVGO", "AXON", "AZN", "BIIB", "BKNG",
    "BKR", "CCEP", "CDNS", "CEG", "CHTR", "CMCSA", "COST", "CPRT", "CRWD", "CSCO",
    "CSX", "CTAS", "DASH", "DDOG", "DLTR", "DXCM", "EA", "EXC", "FAST", "FTNT",
    "GEHC", "GFS", "GILD", "GOOG", "GOOGL", "HON", "IDXX", "INTC", "INTU", "ISRG",
    "KDP", "KLAC", "LIN", "LRCX", "MAR", "MCHP", "MDB", "MDLZ", "MELI", "META",
    "MNST", "MRVL", "MSFT", "MSTR", "MU", "NFLX", "NVDA", "NXPI", "ODFL", "ON",
    "ORLY", "PANW", "PAYX", "PCAR", "PDD", "PEP", "PLTR", "PYPL", "QCOM", "REGN",
    "ROST", "SBUX", "SHOP", "SNOW", "SNPS", "TEAM", "TMUS", "TSLA", "TTD", "TXN",
    "VRSK", "VRTX", "WBD", "WDAY", "XEL", "ZM", "ZS",
]


@dataclass
class UniverseResolution:
    """Resolved universe membership for a given session date."""
    name: str
    effective_date: date
    symbols: list[str]
    survivorship_bias: bool
    source: str
    version_count: int


class UniverseService:
    """Manage effective-dated symbol universes without requiring a DB migration."""

    def __init__(self) -> None:
        self.storage = get_storage()
        self._seed_if_missing()

    def list_universes(self) -> list[dict[str, Any]]:
        """Return available universe manifests."""
        manifest = self._read_manifest()
        universes: list[dict[str, Any]] = []
        for name, entries in sorted(manifest.items()):
            if not entries:
                continue
            latest = entries[-1]
            latest_count = latest.get("symbol_count")
            if latest_count is None:
                payload = self.storage.read_json(
                    self.storage.get_universe_snapshot_path(name, latest["effective_date"])
                )
                latest_count = len(payload.get("symbols", []))
            universes.append({
                "name": name,
                "latest_effective_date": latest["effective_date"],
                "versions": len(entries),
                "latest_symbol_count": latest_count,
                "source": latest.get("source", "upload"),
            })
        return universes

    def upload_csv(
        self,
        universe_name: str,
        csv_bytes: bytes,
        default_effective_date: date | None = None,
        source: str = "upload",
    ) -> dict[str, Any]:
        """Store a universe snapshot from a CSV upload."""
        text = csv_bytes.decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
        if not rows:
            raise DataError("Universe CSV is empty")

        symbols: set[str] = set()
        effective_date = default_effective_date
        for row in rows:
            symbol = (row.get("symbol") or row.get("ticker") or "").strip().upper()
            if not symbol:
                continue
            symbols.add(symbol)
            row_effective = row.get("effective_date") or row.get("as_of_date")
            if row_effective:
                effective_date = date.fromisoformat(row_effective.strip())

        if not symbols:
            raise DataError("Universe CSV must include a symbol or ticker column")
        if effective_date is None:
            raise DataError("Provide an effective date or include an effective_date column in the CSV")

        self.store_snapshot(
            universe_name=universe_name,
            effective_date=effective_date,
            symbols=sorted(symbols),
            source=source,
        )
        return {
            "name": universe_name,
            "effective_date": effective_date.isoformat(),
            "symbol_count": len(symbols),
        }

    def store_snapshot(
        self,
        universe_name: str,
        effective_date: date,
        symbols: list[str],
        source: str = "upload",
    ) -> None:
        """Store a resolved universe snapshot."""
        manifest = self._read_manifest()
        entries = manifest.setdefault(universe_name, [])
        clean_symbols = sorted({symbol.upper() for symbol in symbols if symbol})
        payload = {
            "effective_date": effective_date.isoformat(),
            "symbols": clean_symbols,
            "source": source,
        }

        snapshot_path = self.storage.get_universe_snapshot_path(universe_name, payload["effective_date"])
        self.storage.write_json(payload, snapshot_path)

        entries = [entry for entry in entries if entry["effective_date"] != payload["effective_date"]]
        entries.append({
            "effective_date": payload["effective_date"],
            "path": str(snapshot_path),
            "symbol_count": len(clean_symbols),
            "source": source,
        })
        entries.sort(key=lambda item: item["effective_date"])
        manifest[universe_name] = entries
        self.storage.write_json(manifest, self.storage.get_universe_manifest_path())

    def resolve(self, universe_name: str, session_date: date) -> UniverseResolution:
        """Resolve a universe snapshot for a specific session date."""
        manifest = self._read_manifest()
        entries = manifest.get(universe_name)
        if not entries:
            raise NotFoundError(f"Universe '{universe_name}' not found")

        chosen: dict[str, Any] | None = None
        for entry in entries:
            entry_date = date.fromisoformat(entry["effective_date"])
            if entry_date <= session_date:
                chosen = entry
            elif chosen is None:
                chosen = entry
                break
            else:
                break

        if chosen is None:
            raise NotFoundError(f"No universe snapshots available for '{universe_name}'")

        payload = self.storage.read_json(self.storage.get_universe_snapshot_path(universe_name, chosen["effective_date"]))
        survivorship_bias = date.fromisoformat(chosen["effective_date"]) != session_date
        return UniverseResolution(
            name=universe_name,
            effective_date=date.fromisoformat(chosen["effective_date"]),
            symbols=payload["symbols"],
            survivorship_bias=survivorship_bias,
            source=payload.get("source", chosen.get("source", "upload")),
            version_count=len(entries),
        )

    def collect_symbols_for_range(self, universe_name: str, start_date: date, end_date: date) -> list[str]:
        """Collect the union of symbols needed to cover a backtest range."""
        manifest = self._read_manifest()
        entries = manifest.get(universe_name)
        if not entries:
            raise NotFoundError(f"Universe '{universe_name}' not found")

        candidate_entries = []
        for entry in entries:
            entry_date = date.fromisoformat(entry["effective_date"])
            if entry_date <= end_date:
                candidate_entries.append(entry)

        if not candidate_entries:
            raise NotFoundError(f"No universe snapshots available for '{universe_name}' before {end_date.isoformat()}")

        symbols: set[str] = set()
        for entry in candidate_entries:
            payload = self.storage.read_json(self.storage.get_universe_snapshot_path(universe_name, entry["effective_date"]))
            symbols.update(payload["symbols"])
        return sorted(symbols)

    def _read_manifest(self) -> dict[str, list[dict[str, Any]]]:
        path = self.storage.get_universe_manifest_path()
        if not path.exists():
            return {}
        return self.storage.read_json(path)

    def _seed_if_missing(self) -> None:
        manifest = self._read_manifest()
        if "nasdaq100" in manifest:
            return
        self.store_snapshot(
            universe_name="nasdaq100",
            effective_date=date(2025, 12, 22),
            symbols=SEEDED_NASDAQ_100,
            source="seeded",
        )
