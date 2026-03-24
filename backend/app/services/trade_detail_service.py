"""Build trade drilldown payloads for chart-based analysis."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import polars as pl

from app.infrastructure.storage import get_storage
from app.services.data_service import DataService
from engine.types import BacktestConfig


def _clock(raw: str | None, fallback: str) -> time:
    value = raw or fallback
    hour_str, minute_str = value.split(":")
    return time(hour=int(hour_str), minute=int(minute_str))


def _decode_metadata(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return {"raw": value}
    return {}


def _serialize_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _market_datetime(value: datetime | None, timezone_name: str) -> datetime | None:
    if value is None:
        return None
    market_tz = ZoneInfo(timezone_name)
    if value.tzinfo is None:
        return value.replace(tzinfo=market_tz)
    return value.astimezone(market_tz)


def _frame_datetime(value: datetime, df: pl.DataFrame) -> datetime:
    timestamp_dtype = df.schema.get("timestamp")
    frame_timezone = getattr(timestamp_dtype, "time_zone", None)
    if frame_timezone:
        target_tz = ZoneInfo(frame_timezone)
        if value.tzinfo is None:
            return value.replace(tzinfo=target_tz)
        return value.astimezone(target_tz)
    return value.replace(tzinfo=None)


class TradeDetailService:
    """Expose stable trade ids and chart-ready trade details."""

    def __init__(self) -> None:
        self.storage = get_storage()
        self.data_service = DataService()

    def list_trades(self, backtest_id: str, page: int, page_size: int) -> dict[str, Any]:
        trades_df = self._trade_frame(backtest_id)
        total = len(trades_df)
        offset = (page - 1) * page_size
        page_df = trades_df.slice(offset, page_size)
        items = [self._serialize_trade_row(row) for row in page_df.iter_rows(named=True)]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    def get_trade_summary(self, backtest_id: str, trade_id: str) -> dict[str, Any]:
        row = self._get_trade_row(backtest_id, trade_id)
        return self._serialize_trade_row(row)

    def build_trade_detail(
        self,
        backtest_id: str,
        trade_id: str,
        config: BacktestConfig,
    ) -> dict[str, Any]:
        trade_row = self._get_trade_row(backtest_id, trade_id)
        trade = self._serialize_trade_row(trade_row)
        metrics = self.storage.read_results_metrics(backtest_id)
        strategy_name = str(metrics.get("strategy_class_name") or "")
        strategy_params = dict(metrics.get("strategy_parameters") or {})
        analysis_df, session_df, window = self._load_chart_window(trade_row, config, strategy_params)
        traces = self._load_related_traces(backtest_id, trade_row)
        overlays = self._build_overlay_payload(
            trade=trade_row,
            trade_public=trade,
            config=config,
            strategy_name=strategy_name,
            strategy_params=strategy_params,
            analysis_df=analysis_df,
            session_df=session_df,
            traces=traces,
        )
        candles = [self._serialize_candle(row) for row in session_df.iter_rows(named=True)]
        return {
            "trade": trade,
            "window": window,
            "candles": candles,
            "overlays": overlays,
            "tooling": {
                "drawing_tools": ["trendline", "horizontal_line", "note_pin", "measurement"],
                "persistence": "session",
            },
        }

    def _trade_frame(self, backtest_id: str) -> pl.DataFrame:
        trades_df = self.storage.read_results_trades(backtest_id)
        return trades_df.with_row_index("__trade_index")

    def _get_trade_row(self, backtest_id: str, trade_id: str) -> dict[str, Any]:
        try:
            index = int(trade_id)
        except ValueError as exc:
            raise ValueError(f"Invalid trade id: {trade_id}") from exc
        trades_df = self._trade_frame(backtest_id)
        match = trades_df.filter(pl.col("__trade_index") == index)
        if match.is_empty():
            raise ValueError(f"Trade {trade_id} not found")
        return match.row(0, named=True)

    def _serialize_trade_row(self, row: dict[str, Any]) -> dict[str, Any]:
        item = {
            "trade_id": str(row["__trade_index"]),
            "symbol": row["symbol"],
            "entry_date": _serialize_value(row.get("entry_date")),
            "exit_date": _serialize_value(row.get("exit_date")),
            "action": row["action"],
            "quantity": row["quantity"],
            "entry_price": row["entry_price"],
            "exit_price": row["exit_price"],
            "pnl": row["pnl"],
            "pnl_pct": row["pnl_pct"],
            "hold_period": row["hold_period"],
            "slippage": row.get("slippage", 0.0) or 0.0,
            "commission": row.get("commission", 0.0) or 0.0,
            "entry_timestamp": _serialize_value(row.get("entry_timestamp")),
            "exit_timestamp": _serialize_value(row.get("exit_timestamp")),
            "hold_minutes": row.get("hold_minutes"),
            "exit_reason": row.get("exit_reason"),
            "metadata": _decode_metadata(row.get("metadata")),
        }
        return item

    def _load_chart_window(
        self,
        trade_row: dict[str, Any],
        config: BacktestConfig,
        strategy_params: dict[str, Any],
    ) -> tuple[pl.DataFrame, pl.DataFrame, dict[str, Any]]:
        entry_ts = _market_datetime(trade_row.get("entry_timestamp"), config.timezone)
        exit_ts = _market_datetime(trade_row.get("exit_timestamp"), config.timezone) or entry_ts
        symbol = str(trade_row["symbol"])
        trade_metadata = _decode_metadata(trade_row.get("metadata"))

        if config.is_intraday and isinstance(entry_ts, datetime):
            session_date = entry_ts.date()
            premarket_start = _clock("04:00", "04:00")
            session_close = _clock(
                strategy_params.get("session_close_time") or trade_metadata.get("plan", {}).get("session_close_time"),
                config.session_end,
            )
            market_tz = entry_ts.tzinfo or ZoneInfo(config.timezone)
            session_start_dt = datetime.combine(session_date, premarket_start, tzinfo=market_tz)
            session_end_dt = datetime.combine(session_date, session_close, tzinfo=market_tz)
            analysis_start = session_start_dt - timedelta(days=1)
            analysis_df = self._safe_load_ohlcv(
                symbol,
                analysis_start,
                session_end_dt,
                config.frequency,
                config.timezone,
            )
            if analysis_df.is_empty():
                session_df = analysis_df
            else:
                session_start_bound = _frame_datetime(session_start_dt, analysis_df)
                session_end_bound = _frame_datetime(session_end_dt, analysis_df)
                session_df = analysis_df.filter(
                    (pl.col("timestamp") >= session_start_bound) & (pl.col("timestamp") <= session_end_bound)
                )
            zoom_start = max(session_start_dt, entry_ts - timedelta(minutes=35))
            if isinstance(exit_ts, datetime):
                zoom_end = min(session_end_dt, exit_ts + timedelta(minutes=35))
            else:
                zoom_end = min(session_end_dt, entry_ts + timedelta(minutes=65))
            return analysis_df, session_df, {
                "session_start": session_start_dt.isoformat(),
                "session_end": session_end_dt.isoformat(),
                "zoom_start": zoom_start.isoformat(),
                "zoom_end": zoom_end.isoformat(),
                "timezone": config.timezone,
                "frequency": config.frequency,
            }

        start_date = trade_row.get("entry_date")
        end_date = trade_row.get("exit_date") or start_date
        analysis_start = start_date - timedelta(days=30)
        analysis_end = end_date + timedelta(days=30)
        analysis_df = self._safe_load_ohlcv(symbol, analysis_start, analysis_end, config.frequency, config.timezone)
        session_df = analysis_df.filter(
            (pl.col("date") >= start_date - timedelta(days=5))
            & (pl.col("date") <= end_date + timedelta(days=5))
        )
        return analysis_df, session_df, {
            "session_start": (start_date - timedelta(days=5)).isoformat(),
            "session_end": (end_date + timedelta(days=5)).isoformat(),
            "zoom_start": start_date.isoformat(),
            "zoom_end": end_date.isoformat(),
            "timezone": config.timezone,
            "frequency": config.frequency,
        }

    def _ensure_session_columns(self, df: pl.DataFrame) -> pl.DataFrame:
        if "session_date" not in df.columns:
            if "timestamp" in df.columns:
                df = df.with_columns(pl.col("timestamp").dt.date().alias("session_date"))
            elif "date" in df.columns:
                df = df.with_columns(pl.col("date").alias("session_date"))
        return df

    def _safe_load_ohlcv(
        self,
        symbol: str,
        start: date | datetime,
        end: date | datetime,
        frequency: str,
        timezone_name: str,
    ) -> pl.DataFrame:
        try:
            return self._ensure_session_columns(
                self.data_service.load_ohlcv([symbol], start, end, frequency)
            )
        except Exception:
            if frequency == "1d":
                return pl.DataFrame(
                    schema={
                        "symbol": pl.Utf8,
                        "date": pl.Date,
                        "session_date": pl.Date,
                        "open": pl.Float64,
                        "high": pl.Float64,
                        "low": pl.Float64,
                        "close": pl.Float64,
                        "volume": pl.Int64,
                        "frequency": pl.Utf8,
                    }
                )
            return pl.DataFrame(
                schema={
                    "symbol": pl.Utf8,
                    "timestamp": pl.Datetime("us", time_zone=timezone_name),
                    "session_date": pl.Date,
                    "date": pl.Date,
                    "open": pl.Float64,
                    "high": pl.Float64,
                    "low": pl.Float64,
                    "close": pl.Float64,
                    "volume": pl.Int64,
                    "frequency": pl.Utf8,
                }
            )

    def _load_related_traces(self, backtest_id: str, trade_row: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            traces_df = self.storage.read_results_traces(backtest_id)
        except Exception:
            return []

        entry_date = trade_row.get("entry_date")
        symbol = trade_row.get("symbol")
        filtered = traces_df.filter((pl.col("symbol") == symbol) & (pl.col("date") == entry_date))
        traces: list[dict[str, Any]] = []
        for row in filtered.iter_rows(named=True):
            gates = json.loads(row.get("gates_json", "[]"))
            order = json.loads(row.get("order_json", "{}"))
            traces.append({
                "timestamp": row.get("timestamp"),
                "trace_type": row.get("trace_type"),
                "action": row.get("action"),
                "bar_open": row.get("bar_open"),
                "bar_high": row.get("bar_high"),
                "bar_low": row.get("bar_low"),
                "bar_close": row.get("bar_close"),
                "gates": gates,
                "order": order,
                "metadata": json.loads(row.get("metadata_json", "{}")),
                "indicators": json.loads(row.get("indicators_json", "{}")),
            })
        return traces

    def _build_overlay_payload(
        self,
        trade: dict[str, Any],
        trade_public: dict[str, Any],
        config: BacktestConfig,
        strategy_name: str,
        strategy_params: dict[str, Any],
        analysis_df: pl.DataFrame,
        session_df: pl.DataFrame,
        traces: list[dict[str, Any]],
    ) -> dict[str, Any]:
        overlays = {
            "lines": [],
            "series": [],
            "zones": [],
            "markers": [],
            "annotations": [],
        }
        metadata = trade_public.get("metadata", {})
        entry_ts = trade.get("entry_timestamp")
        exit_ts = trade.get("exit_timestamp")

        overlays["lines"].append({
            "id": "entry-price",
            "label": "Entry",
            "value": float(trade["entry_price"]),
            "color": "#38bdf8",
            "style": "solid",
            "source": "trade",
        })
        overlays["lines"].append({
            "id": "exit-price",
            "label": "Exit",
            "value": float(trade["exit_price"]),
            "color": "#f59e0b",
            "style": "solid",
            "source": "trade",
        })

        if isinstance(entry_ts, datetime):
            overlays["markers"].append({
                "id": "entry-marker",
                "time": entry_ts.isoformat(),
                "price": float(trade["entry_price"]),
                "position": "belowBar",
                "shape": "arrowUp",
                "color": "#22c55e",
                "text": f"Entry {trade_public['symbol']}",
                "source": "trade",
            })
        if isinstance(exit_ts, datetime):
            overlays["markers"].append({
                "id": "exit-marker",
                "time": exit_ts.isoformat(),
                "price": float(trade["exit_price"]),
                "position": "aboveBar",
                "shape": "arrowDown",
                "color": "#f97316",
                "text": trade_public.get("exit_reason") or "Exit",
                "source": "trade",
            })

        exit_fills = metadata.get("exit_fills", [])
        for index, fill in enumerate(exit_fills):
            timestamp = fill.get("timestamp")
            if not timestamp:
                continue
            overlays["markers"].append({
                "id": f"exit-fill-{index}",
                "time": str(timestamp),
                "price": float(fill.get("price", trade["exit_price"])),
                "position": "aboveBar",
                "shape": "circle",
                "color": "#fb7185",
                "text": fill.get("exit_reason") or f"Exit {index + 1}",
                "source": "trade",
            })

        screen_trace = next((trace for trace in traces if trace.get("trace_type") == "screen"), None)
        entry_trace = next((trace for trace in traces if trace.get("trace_type") == "entry"), None)
        exit_trace = next((trace for trace in traces if trace.get("trace_type") == "exit"), None)

        if screen_trace and screen_trace.get("timestamp") is not None:
            passed = [gate["gate_name"] for gate in screen_trace.get("gates", []) if gate.get("passed")]
            failed = [gate["gate_name"] for gate in screen_trace.get("gates", []) if not gate.get("passed")]
            overlays["annotations"].append({
                "id": "screen-annotation",
                "time": screen_trace["timestamp"].isoformat() if isinstance(screen_trace["timestamp"], datetime) else str(screen_trace["timestamp"]),
                "price": float(screen_trace.get("bar_high") or trade["entry_price"]),
                "title": "Setup Evaluation",
                "body": f"Passed: {', '.join(passed[:4]) or 'none'}. Failed: {', '.join(failed[:2]) or 'none'}.",
                "anchor": "top",
                "source": "trace",
            })

        if entry_trace and entry_trace.get("timestamp") is not None:
            entry_time = entry_trace["timestamp"].isoformat() if isinstance(entry_trace["timestamp"], datetime) else str(entry_trace["timestamp"])
            overlays["annotations"].append({
                "id": "entry-annotation",
                "time": entry_time,
                "price": float(entry_trace.get("bar_low") or trade["entry_price"]),
                "title": "Entry Trigger",
                "body": entry_trace.get("metadata", {}).get("reason") or "The strategy submitted the long entry here.",
                "anchor": "bottom",
                "source": "trace",
            })

        if exit_trace and exit_trace.get("timestamp") is not None:
            exit_time = exit_trace["timestamp"].isoformat() if isinstance(exit_trace["timestamp"], datetime) else str(exit_trace["timestamp"])
            overlays["annotations"].append({
                "id": "exit-annotation",
                "time": exit_time,
                "price": float(exit_trace.get("bar_high") or trade["exit_price"]),
                "title": "Exit Trigger",
                "body": exit_trace.get("metadata", {}).get("reason") or trade_public.get("exit_reason") or "The strategy exited here.",
                "anchor": "top",
                "source": "trace",
            })

        if strategy_name == "OpeningLong5mNasdaq100":
            self._extend_opening_overlays(
                overlays=overlays,
                trade=trade,
                trade_public=trade_public,
                analysis_df=analysis_df,
                session_df=session_df,
                traces=traces,
                strategy_params=strategy_params,
            )

        return overlays

    def _extend_opening_overlays(
        self,
        overlays: dict[str, Any],
        trade: dict[str, Any],
        trade_public: dict[str, Any],
        analysis_df: pl.DataFrame,
        session_df: pl.DataFrame,
        traces: list[dict[str, Any]],
        strategy_params: dict[str, Any],
    ) -> None:
        if session_df.is_empty():
            return

        entry_ts = trade.get("entry_timestamp")
        if not isinstance(entry_ts, datetime):
            return
        session_date = entry_ts.date()
        previous_session_dates = sorted(
            value for value in analysis_df["session_date"].unique().to_list() if value < session_date
        )
        if not previous_session_dates:
            return

        previous_session_date = previous_session_dates[-1]
        previous_end = _clock(strategy_params.get("reference_session_end_time"), "15:55")
        ranking_time = _clock(strategy_params.get("ranking_time"), "09:30")
        overnight_end = _clock(strategy_params.get("overnight_session_end"), "09:29")
        ema_period = int(strategy_params.get("ema_period", 200))

        previous_regular = analysis_df.filter(
            (pl.col("session_date") == previous_session_date)
            & (pl.col("timestamp").dt.time() >= ranking_time)
            & (pl.col("timestamp").dt.time() <= previous_end)
        )
        overnight = analysis_df.filter(
            (pl.col("session_date") == session_date)
            & (pl.col("timestamp").dt.time() >= _clock(strategy_params.get("overnight_session_start"), "04:00"))
            & (pl.col("timestamp").dt.time() <= overnight_end)
        )
        if previous_regular.is_empty() or overnight.is_empty():
            return

        candle_map: dict[str, dict[str, Any]] = {}
        for label in ("09:25", "09:30", "09:35", "09:40"):
            bar = session_df.filter(pl.col("timestamp").dt.strftime("%H:%M") == label)
            if not bar.is_empty():
                candle_map[label] = bar.row(0, named=True)

        if {"09:25", "09:30", "09:35"} - set(candle_map):
            return

        yesterday_high = float(previous_regular["high"].max())
        yesterday_low = float(previous_regular["low"].min())
        yesterday_mid = yesterday_low + (yesterday_high - yesterday_low) * float(strategy_params.get("yesterday_range_floor", 0.5))
        overnight_high = float(overnight["high"].max())
        candle_930 = candle_map["09:30"]
        candle_935 = candle_map["09:35"]
        candle_925 = candle_map["09:25"]
        optional_highs = [float(candle_930["high"]), float(candle_935["high"])]
        if "09:40" in candle_map:
            optional_highs.append(float(candle_map["09:40"]["high"]))
        primary_target = max(optional_highs)
        reward_to_risk = float(strategy_params.get("reward_to_risk", 1.0) or 1.0)
        stop_price = float(trade["entry_price"]) - abs(primary_target - float(trade["entry_price"])) / max(reward_to_risk, 1e-9)

        ema_df = session_df.select(["timestamp", "close"]).with_columns(
            pl.col("close").ewm_mean(span=ema_period, adjust=False).alias("ema_200")
        )
        overlays["series"].append({
            "id": "ema-200",
            "label": f"EMA {ema_period}",
            "color": "#ef4444",
            "source": "opening_long",
            "points": [
                {"time": row["timestamp"].isoformat(), "value": float(row["ema_200"])}
                for row in ema_df.iter_rows(named=True)
                if row.get("ema_200") is not None
            ],
        })

        overlays["lines"].extend([
            {
                "id": "overnight-high",
                "label": "Overnight High",
                "value": overnight_high,
                "color": "#60a5fa",
                "style": "dashed",
                "source": "opening_long",
            },
            {
                "id": "yesterday-high",
                "label": "Yesterday High",
                "value": yesterday_high,
                "color": "#facc15",
                "style": "solid",
                "source": "opening_long",
            },
            {
                "id": "yesterday-mid",
                "label": "Yesterday Midpoint",
                "value": yesterday_mid,
                "color": "#fde68a",
                "style": "dotted",
                "source": "opening_long",
            },
            {
                "id": "stop-price",
                "label": "Stop",
                "value": stop_price,
                "color": "#f87171",
                "style": "dashed",
                "source": "opening_long",
            },
            {
                "id": "primary-target",
                "label": "Primary Target",
                "value": primary_target,
                "color": "#4ade80",
                "style": "solid",
                "source": "opening_long",
            },
        ])

        split_target_floor = float(strategy_params.get("split_target_floor", 0.8))
        yesterday_range = max(yesterday_high - yesterday_low, 0.0)
        if yesterday_range > 0 and float(candle_930["close"]) < yesterday_high:
            yesterday_progress = (float(candle_930["close"]) - yesterday_low) / yesterday_range
            if yesterday_progress >= split_target_floor and yesterday_high > primary_target:
                overlays["lines"].append({
                    "id": "secondary-target",
                    "label": "Secondary Target",
                    "value": yesterday_high,
                    "color": "#86efac",
                    "style": "dashed",
                    "source": "opening_long",
                })

        fvg_lower = float(candle_925["high"])
        fvg_upper = float(candle_935["low"])
        if fvg_upper > fvg_lower:
            overlays["zones"].append({
                "id": "bullish-fvg",
                "label": "Bullish FVG",
                "start_time": candle_925["timestamp"].isoformat(),
                "end_time": candle_935["timestamp"].isoformat(),
                "lower": fvg_lower,
                "upper": fvg_upper,
                "color": "rgba(56, 189, 248, 0.18)",
                "source": "opening_long",
            })

        overlays["zones"].append({
            "id": "displacement-candle",
            "label": "09:30 Displacement",
            "start_time": candle_930["timestamp"].isoformat(),
            "end_time": candle_930["timestamp"].isoformat(),
            "lower": float(candle_930["low"]),
            "upper": float(candle_930["high"]),
            "color": "rgba(34, 197, 94, 0.12)",
            "source": "opening_long",
        })

        overlays["markers"].extend([
            {
                "id": "candle-2",
                "time": candle_930["timestamp"].isoformat(),
                "price": float(candle_930["high"]),
                "position": "aboveBar",
                "shape": "square",
                "color": "#22c55e",
                "text": "Candle 2",
                "source": "opening_long",
            },
            {
                "id": "candle-3",
                "time": candle_935["timestamp"].isoformat(),
                "price": float(candle_935["high"]),
                "position": "aboveBar",
                "shape": "circle",
                "color": "#38bdf8",
                "text": "Candle 3",
                "source": "opening_long",
            },
        ])

        if "09:40" in candle_map:
            overlays["markers"].append({
                "id": "candle-4",
                "time": candle_map["09:40"]["timestamp"].isoformat(),
                "price": float(candle_map["09:40"]["low"]),
                "position": "belowBar",
                "shape": "circle",
                "color": "#f97316",
                "text": "Candle 4",
                "source": "opening_long",
            })

        exit_reason = trade_public.get("exit_reason") or "exit"
        overlays["annotations"].extend([
            {
                "id": "opening-breakout",
                "time": candle_930["timestamp"].isoformat(),
                "price": float(candle_930["close"]),
                "title": "Opening Breakout",
                "body": "09:30 closed above the overnight / yesterday reference levels and formed the displacement candle.",
                "anchor": "top",
                "source": "opening_long",
            },
            {
                "id": "fvg-confirmation",
                "time": candle_935["timestamp"].isoformat(),
                "price": float(candle_935["low"]),
                "title": "FVG Confirmation",
                "body": "09:25 high stayed below the 09:35 low, leaving the bullish fair value gap intact.",
                "anchor": "bottom",
                "source": "opening_long",
            },
            {
                "id": "exit-callout",
                "time": trade["exit_timestamp"].isoformat() if isinstance(trade.get("exit_timestamp"), datetime) else trade_public["exit_timestamp"],
                "price": float(trade["exit_price"]),
                "title": "Trade Exit",
                "body": f"The position closed via {exit_reason}.",
                "anchor": "top",
                "source": "opening_long",
            },
        ])

        entry_trace = next((trace for trace in traces if trace.get("trace_type") == "entry"), None)
        if entry_trace and entry_trace.get("metadata", {}).get("stop_price") is not None:
            overlays["lines"] = [
                line
                for line in overlays["lines"]
                if line["id"] != "stop-price"
            ]
            overlays["lines"].append({
                "id": "stop-price",
                "label": "Stop",
                "value": float(entry_trace["metadata"]["stop_price"]),
                "color": "#f87171",
                "style": "dashed",
                "source": "opening_long",
            })

    def _serialize_candle(self, row: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "symbol": row.get("symbol"),
            "date": _serialize_value(row.get("date")),
            "timestamp": _serialize_value(row.get("timestamp")),
            "session_date": _serialize_value(row.get("session_date")),
            "frequency": row.get("frequency"),
            "open": row.get("open"),
            "high": row.get("high"),
            "low": row.get("low"),
            "close": row.get("close"),
            "volume": row.get("volume"),
        }
        return payload
