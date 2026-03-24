"""AI explanation service for decision traces."""

from typing import Any

from app.core.exceptions import NotFoundError, StorageError
from app.infrastructure.llm_client import get_llm_client
from app.infrastructure.storage import get_storage
from engine.trace.trace_writer import TraceWriter


class ExplanationService:
    """Service for generating AI explanations of decision traces."""

    CACHE_VERSION = 3

    def __init__(self):
        self.storage = get_storage()
        self.llm_client = get_llm_client()

    async def explain_trace(
        self,
        backtest_id: str,
        date_str: str,
        symbol: str,
        timestamp: str | None = None,
        trace_type: str | None = None,
        action: str | None = None,
    ) -> dict[str, Any]:
        """Generate an AI explanation for a specific decision trace.

        Args:
            backtest_id: The backtest ID.
            date_str: ISO date string (e.g., "2023-01-15").
            symbol: The symbol to explain.

        Returns:
            Dictionary with the explanation and trace metadata.
        """
        symbol = symbol.upper()
        cache_slot = self._build_cache_slot(date_str, timestamp, trace_type, action)

        try:
            cached = self.storage.read_cached_explanation(backtest_id, cache_slot, symbol)
            if cached.get("cache_version", 1) == self.CACHE_VERSION:
                return {
                    **cached,
                    "backtest_id": backtest_id,
                    "date": date_str,
                    "symbol": symbol,
                    "timestamp": cached.get("timestamp", timestamp),
                    "trace_type": cached.get("trace_type", trace_type),
                    "cached": True,
                }
        except StorageError:
            pass

        # Load traces
        try:
            traces_df = self.storage.read_results_traces(backtest_id)
        except Exception:
            raise NotFoundError(f"No traces found for backtest {backtest_id}")

        # Filter to the specific date/symbol
        import polars as pl
        from datetime import date

        target_date = date.fromisoformat(date_str)
        filtered = traces_df.filter(
            (pl.col("date") == target_date) & (pl.col("symbol") == symbol)
        )
        if timestamp:
            normalized_timestamp = timestamp.replace("T", " ")
            filtered = filtered.filter(pl.col("timestamp").cast(pl.Utf8).str.starts_with(normalized_timestamp))
        if trace_type:
            filtered = filtered.filter(pl.col("trace_type") == trace_type)
        if action:
            filtered = filtered.filter(pl.col("action") == action)

        if filtered.is_empty():
            raise NotFoundError(
                f"No trace found for {symbol} on {date_str} in backtest {backtest_id}"
            )

        # Parse the trace row
        row = filtered.row(0, named=True)
        trace_dict = TraceWriter.parse_trace_row(row)

        # Generate explanation
        explanation = await self.llm_client.explain_decision_trace(trace_dict)

        # Build gate summary
        gates = trace_dict.get("gates", [])
        gates_summary = {g["gate_name"]: g["passed"] for g in gates}

        payload = {
            "backtest_id": backtest_id,
            "date": date_str,
            "symbol": symbol,
            "timestamp": trace_dict.get("timestamp").isoformat() if trace_dict.get("timestamp") else timestamp,
            "trace_type": trace_dict.get("trace_type", trace_type),
            "explanation": explanation,
            "action": trace_dict.get("action") or trace_dict.get("order", {}).get("action", "unknown"),
            "gates_summary": gates_summary,
            "cache_version": self.CACHE_VERSION,
            "cached": False,
        }
        self.storage.write_cached_explanation(backtest_id, cache_slot, symbol, payload)
        return payload

    @staticmethod
    def _build_cache_slot(
        date_str: str,
        timestamp: str | None,
        trace_type: str | None,
        action: str | None,
    ) -> str:
        """Build a cache slot that is unique to a specific trace row."""
        parts = [date_str]
        if timestamp:
            parts.append(timestamp)
        if trace_type:
            parts.append(trace_type.lower())
        if action:
            parts.append(action.lower())
        return "__".join(parts)
