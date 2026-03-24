"""Writes decision traces to Parquet format."""

import json
from pathlib import Path
from typing import Any

import polars as pl

from engine.trace.trace_schema import DecisionTrace

TRACE_SCHEMA: dict[str, pl.DataType] = {
    "backtest_id": pl.Utf8,
    "date": pl.Date,
    "timestamp": pl.Datetime,
    "symbol": pl.Utf8,
    "bar_open": pl.Float64,
    "bar_high": pl.Float64,
    "bar_low": pl.Float64,
    "bar_close": pl.Float64,
    "bar_volume": pl.Int64,
    "action": pl.Utf8,
    "signal_value": pl.Float64,
    "gates_passed": pl.Int32,
    "gates_failed": pl.Int32,
    "gates_json": pl.Utf8,
    "order_json": pl.Utf8,
    "portfolio_state_json": pl.Utf8,
    "indicators_json": pl.Utf8,
    "fill_price": pl.Float64,
    "fill_quantity": pl.Float64,
    "slippage": pl.Float64,
    "commission": pl.Float64,
    "timestamp_ns": pl.Int64,
    "trace_type": pl.Utf8,
    "metadata_json": pl.Utf8,
}


class TraceWriter:
    """Converts decision traces to Polars DataFrames and writes to Parquet."""

    @staticmethod
    def traces_to_dataframe(traces: list[DecisionTrace]) -> pl.DataFrame:
        """Convert a list of DecisionTrace objects to a Polars DataFrame."""
        if not traces:
            return pl.DataFrame(schema=TRACE_SCHEMA)

        rows = []
        for trace in traces:
            rows.append({
                "backtest_id": trace.backtest_id,
                "date": trace.date,
                "timestamp": trace.timestamp,
                "symbol": trace.symbol,
                "bar_open": trace.bar_open,
                "bar_high": trace.bar_high,
                "bar_low": trace.bar_low,
                "bar_close": trace.bar_close,
                "bar_volume": trace.bar_volume,
                "action": trace.order.action,
                "signal_value": trace.signal_value,
                "gates_passed": trace.gates_passed,
                "gates_failed": trace.gates_failed,
                "gates_json": json.dumps([g.to_dict() for g in trace.gates]),
                "order_json": json.dumps(trace.order.to_dict()),
                "portfolio_state_json": json.dumps(trace.portfolio_state),
                "indicators_json": json.dumps(trace.indicators),
                "fill_price": trace.order.fill_price,
                "fill_quantity": trace.order.fill_quantity,
                "slippage": trace.order.slippage,
                "commission": trace.order.commission,
                "timestamp_ns": trace.timestamp_ns,
                "trace_type": trace.trace_type,
                "metadata_json": json.dumps(trace.metadata),
            })

        return pl.from_dicts(rows, schema=TRACE_SCHEMA, infer_schema_length=None, strict=False)

    @staticmethod
    def write_traces(traces: list[DecisionTrace], path: Path) -> int:
        """Write traces to a Parquet file. Returns number of rows written."""
        df = TraceWriter.traces_to_dataframe(traces)
        path.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(str(path), compression="zstd")
        return len(df)

    @staticmethod
    def read_traces(path: Path) -> pl.DataFrame:
        """Read traces from a Parquet file."""
        return pl.read_parquet(str(path))

    @staticmethod
    def parse_trace_row(row: dict[str, Any]) -> dict[str, Any]:
        """Parse a trace row from the DataFrame back into a rich dict."""
        result = dict(row)
        result["gates"] = json.loads(result.pop("gates_json", "[]"))
        result["order"] = json.loads(result.pop("order_json", "{}"))
        result["portfolio_state"] = json.loads(result.pop("portfolio_state_json", "{}"))
        result["indicators"] = json.loads(result.pop("indicators_json", "{}"))
        result["metadata"] = json.loads(result.pop("metadata_json", "{}"))
        return result
