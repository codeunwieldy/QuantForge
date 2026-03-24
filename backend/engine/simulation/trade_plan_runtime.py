"""Shared intraday trade-plan runtime for event-driven style backtests."""

from __future__ import annotations

import math
import time
from datetime import date, datetime
from typing import Any

import polars as pl

from engine.data.time_utils import ensure_market_datetime
from engine.simulation.base import BacktestResult
from engine.strategy.features import compute_all_indicators
from engine.strategy.ir import (
    BaseStrategy,
    BracketState,
    CandidateEvaluation,
    CandidateGate,
    StrategyData,
    TradePlan,
)
from engine.trace.trace_schema import DecisionTrace, GateResult, OrderDecision
from engine.trace.trace_writer import TraceWriter
from engine.types import BacktestConfig, BarData, Fill, OrderAction, PortfolioState, TradeRecord


def _parse_clock(raw: str):
    hours, minutes = raw.split(":")
    return datetime.strptime(f"{hours}:{minutes}", "%H:%M").time()


class TradePlanRuntime:
    """Execute timestamp-aware trade plans with simple bracket order handling."""

    def __init__(
        self,
        config: BacktestConfig,
        strategy: BaseStrategy,
        backtest_id: str,
        execution_engine: Any,
        report_progress,
        cancelled,
    ) -> None:
        self.config = config
        self.strategy = strategy
        self.backtest_id = backtest_id
        self.execution_engine = execution_engine
        self.report_progress = report_progress
        self.cancelled = cancelled
        self._portfolio = PortfolioState(cash=config.initial_capital, equity=config.initial_capital)
        self._all_indicators: dict[str, dict[str, Any]] = {}
        self._active_brackets: dict[str, BracketState] = {}
        self._open_positions: dict[str, dict[str, Any]] = {}
        self._completed_trades: list[TradeRecord] = []
        self._equity_curve: list[dict[str, Any]] = []
        self._portfolio_series: list[dict[str, Any]] = []
        self._traces: list[DecisionTrace] = []
        self._traded_sessions: set[tuple[str, date]] = set()

    def run(self, data: pl.DataFrame) -> BacktestResult:
        """Run the intraday trade-plan backtest."""
        start_time = time.time()
        data = data.sort(["timestamp", "symbol"])
        raw_timestamps = data["timestamp"].unique().sort().to_list()
        effective_start = ensure_market_datetime(self.config.effective_start)
        effective_end = ensure_market_datetime(self.config.effective_end, end_of_day=True)
        session_close_time = _parse_clock(getattr(self.strategy, "session_close_time", self.config.session_end))
        if raw_timestamps and getattr(raw_timestamps[0], "tzinfo", None) is None:
            effective_start = effective_start.replace(tzinfo=None)
            effective_end = effective_end.replace(tzinfo=None)
        timestamps = [
            timestamp
            for timestamp in raw_timestamps
            if effective_start <= timestamp <= effective_end and timestamp.time() <= session_close_time
        ]
        symbols = sorted(data["symbol"].unique().to_list())

        for symbol in symbols:
            self._all_indicators[symbol] = compute_all_indicators(data, symbol)

        total_bars = len(timestamps)
        for bar_idx, current_timestamp in enumerate(timestamps):
            if self.cancelled():
                break

            current_rows = data.filter(pl.col("timestamp") == current_timestamp)
            session_date = current_rows["session_date"][0]
            current_bars = {
                row["symbol"]: BarData(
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
                for row in current_rows.iter_rows(named=True)
            }

            self._process_scheduled_entries(current_timestamp, current_bars)
            self._process_active_brackets(current_timestamp, current_bars)
            self._screen_for_trade_plans(data, current_timestamp, session_date, current_bars, bar_idx)
            self._mark_to_market(current_timestamp, session_date, current_bars)

            if bar_idx % max(1, total_bars // 100) == 0:
                self.report_progress((bar_idx + 1) / max(total_bars, 1), f"Processing {current_timestamp}...")

        result = BacktestResult(
            backtest_id=self.backtest_id,
            config=self.config,
            equity_curve=self._equity_curve,
            trades=self._completed_trades,
            portfolio_series=self._portfolio_series,
            total_bars_processed=total_bars,
            execution_time_seconds=time.time() - start_time,
            traces_df=TraceWriter.traces_to_dataframe(self._traces),
            portfolio_df=pl.DataFrame(self._portfolio_series) if self._portfolio_series else None,
        )
        result.trades_df = result.to_trades_dataframe()
        result.metrics = {"intraday_research": self._build_research_payload()}
        self.report_progress(1.0, "Backtest complete")
        return result

    def _screen_for_trade_plans(
        self,
        data: pl.DataFrame,
        current_timestamp: datetime,
        session_date: date,
        current_bars: dict[str, BarData],
        bar_idx: int,
    ) -> None:
        universe_schedule = self.config.metadata.get("universe_schedule", {})
        universe_symbols = universe_schedule.get(session_date.isoformat(), self.config.symbols)
        snapshot = {symbol: _bar_to_snapshot(bar) for symbol, bar in current_bars.items()}
        strategy_data = StrategyData(
            ohlcv=data,
            all_ohlcv=data,
            indicators=self._all_indicators,
            current_date=session_date,
            current_bar_idx=bar_idx,
            current_timestamp=current_timestamp,
            session_date=session_date,
            current_bar_snapshot=snapshot,
            universe_metadata={
                "symbols": universe_symbols,
                "source": self.config.universe_name or self.config.universe_mode,
                "survivorship_bias": self.config.metadata.get("universe_bias_flags", {}).get(session_date.isoformat(), False),
            },
        )
        frame = self.strategy.generate_trade_plans(strategy_data)
        for evaluation in frame.evaluations:
            self._append_candidate_trace(current_bars.get(evaluation.symbol), evaluation)
        for plan in frame.plans:
            key = (plan.symbol, session_date)
            if key in self._traded_sessions or plan.symbol in self._active_brackets:
                continue
            self._active_brackets[plan.symbol] = BracketState(plan=plan, metadata=dict(plan.metadata))

    def _process_scheduled_entries(self, current_timestamp: datetime, current_bars: dict[str, BarData]) -> None:
        for symbol, state in list(self._active_brackets.items()):
            if state.status != "scheduled" or current_timestamp < state.plan.activation_timestamp:
                continue
            bar = current_bars.get(symbol)
            if bar is None:
                continue
            self._activate_plan(state, bar)

    def _activate_plan(self, state: BracketState, bar: BarData) -> None:
        entry_time = str(state.plan.metadata.get("entry_time", bar.timestamp.strftime("%H:%M")))
        primary_target = state.plan.targets[0].price if state.plan.targets else None
        if primary_target is None or primary_target <= bar.open:
            self._append_runtime_trace(
                bar,
                action="block",
                trace_type="entry",
                gates=[GateResult("entry_window", False, f"Primary target is not above the {entry_time} open")],
                metadata={"reason": "invalid_target_distance", **state.plan.metadata},
            )
            state.status = "cancelled"
            self._active_brackets.pop(bar.symbol, None)
            return

        risk_per_share = abs(primary_target - bar.open) / max(state.plan.reward_to_risk, 1e-9)
        quantity = math.floor(state.plan.risk_budget / max(risk_per_share, 1e-9))
        if quantity <= 0:
            self._append_runtime_trace(
                bar,
                action="block",
                trace_type="entry",
                gates=[
                    GateResult(
                        "position_sizing",
                        False,
                        "Risk budget produced zero shares",
                        risk_per_share,
                        state.plan.risk_budget,
                    )
                ],
                metadata={"reason": "zero_quantity", **state.plan.metadata},
            )
            state.status = "cancelled"
            self._active_brackets.pop(bar.symbol, None)
            return

        fill = _create_fill(self.execution_engine, bar, OrderAction.BUY, quantity, base_price=bar.open)
        state.quantity = fill.quantity
        state.remaining_quantity = fill.quantity
        state.entry_price = fill.fill_price
        state.stop_price = fill.fill_price - risk_per_share
        state.entry_timestamp = bar.timestamp
        state.status = "open"
        state.metadata["entry_commission"] = fill.commission
        state.metadata["entry_slippage"] = fill.slippage
        state.metadata["risk_per_share"] = risk_per_share
        fill.metadata["plan_metadata"] = {
            **state.plan.metadata,
            "stop_price": state.stop_price,
            "targets": [
                {"label": target.label, "price": target.price, "quantity_pct": target.quantity_pct}
                for target in state.plan.targets
            ],
        }
        self._apply_fill(fill, bar.timestamp, exit_reason=None)
        self._traded_sessions.add((bar.symbol, bar.session_date))
        self._append_runtime_trace(
            bar,
            action="buy",
            trace_type="entry",
            gates=[GateResult("entry_window", True, f"Entered on the {entry_time} open")],
            quantity=fill.quantity,
            fill=fill,
            metadata={
                "stop_price": state.stop_price,
                "targets": [target.label for target in state.plan.targets],
                **state.plan.metadata,
            },
        )

    def _process_active_brackets(self, current_timestamp: datetime, current_bars: dict[str, BarData]) -> None:
        for symbol, state in list(self._active_brackets.items()):
            if state.status != "open":
                continue
            bar = current_bars.get(symbol)
            if bar is None:
                continue

            pending_targets = self._pending_targets(state)
            if bar.low <= float(state.stop_price) and any(bar.high >= target.price for target in pending_targets):
                self._exit_position(state, bar, float(state.stop_price), "stop_loss")
                continue
            if bar.low <= float(state.stop_price):
                self._exit_position(state, bar, float(state.stop_price), "stop_loss")
                continue

            for index, target in enumerate(pending_targets):
                if state.remaining_quantity <= 0:
                    break
                if bar.high < target.price:
                    continue
                if index == len(pending_targets) - 1:
                    quantity = state.remaining_quantity
                else:
                    quantity = max(1, min(state.remaining_quantity, int(round(state.quantity * target.quantity_pct))))
                self._exit_position(state, bar, target.price, target.label, quantity)

            close_time = state.plan.metadata.get("session_close_time", self.config.session_end)
            if bar.timestamp.time().strftime("%H:%M") == close_time and state.remaining_quantity > 0:
                self._exit_position(state, bar, bar.close, "session_close", state.remaining_quantity)

    def _pending_targets(self, state: BracketState):
        return [target for target in state.plan.targets if target.label not in state.completed_targets]

    def _exit_position(
        self,
        state: BracketState,
        bar: BarData,
        price: float,
        reason: str,
        quantity: int | None = None,
    ) -> None:
        exit_qty = quantity or state.remaining_quantity
        fill = _create_fill(self.execution_engine, bar, OrderAction.SELL, exit_qty, base_price=price, clamp_to_bar=False)
        self._apply_fill(fill, bar.timestamp, exit_reason=reason)
        state.remaining_quantity -= fill.quantity
        if reason in {target.label for target in state.plan.targets}:
            state.completed_targets.append(reason)
        self._append_runtime_trace(
            bar,
            action="sell",
            trace_type="exit",
            gates=[GateResult(reason, True, f"Exited via {reason}")],
            quantity=fill.quantity,
            fill=fill,
            metadata={"reason": reason, **state.plan.metadata},
        )
        if state.remaining_quantity <= 0:
            state.status = "closed"
            self._active_brackets.pop(bar.symbol, None)

    def _mark_to_market(self, current_timestamp: datetime, session_date: date, current_bars: dict[str, BarData]) -> None:
        for symbol, position in self._portfolio.positions.items():
            bar = current_bars.get(symbol)
            if bar is None:
                continue
            position.market_value = position.quantity * bar.close
            position.unrealized_pnl = (bar.close - position.avg_entry_price) * position.quantity
        self._portfolio.timestamp = current_timestamp
        self._portfolio.equity = self._portfolio.cash + sum(position.market_value for position in self._portfolio.positions.values())
        self._equity_curve.append({
            "date": session_date,
            "timestamp": current_timestamp,
            "equity": self._portfolio.equity,
            "cash": self._portfolio.cash,
            "invested": self._portfolio.equity - self._portfolio.cash,
        })
        self._portfolio_series.append({
            "date": session_date,
            "timestamp": current_timestamp,
            **self._portfolio.to_dict(),
        })

    def _apply_fill(self, fill: Fill, fill_timestamp: datetime, exit_reason: str | None) -> None:
        position = self._portfolio.get_position(fill.symbol)
        self._portfolio.cash -= fill.commission

        if fill.action == OrderAction.BUY:
            total_cost = position.quantity * position.avg_entry_price + fill.quantity * fill.fill_price
            position.quantity += fill.quantity
            position.avg_entry_price = total_cost / position.quantity if position.quantity > 0 else 0.0
            self._portfolio.cash -= fill.fill_price * fill.quantity
            if fill.symbol not in self._open_positions:
                self._open_positions[fill.symbol] = {
                    "date": fill_timestamp.date(),
                    "timestamp": fill_timestamp,
                    "price": fill.fill_price,
                    "quantity": fill.quantity,
                    "plan_metadata": fill.metadata.get("plan_metadata", {}),
                    "stop_price": fill.metadata.get("plan_metadata", {}).get("stop_price"),
                    "targets": fill.metadata.get("plan_metadata", {}).get("targets", []),
                    "total_commission": fill.commission,
                    "total_slippage": fill.slippage,
                    "exit_fills": [],
                }
        else:
            entry_info = self._open_positions.get(fill.symbol, {})
            entry_info.setdefault("total_commission", 0.0)
            entry_info.setdefault("total_slippage", 0.0)
            entry_info.setdefault("exit_fills", [])
            entry_info["total_commission"] += fill.commission
            entry_info["total_slippage"] += fill.slippage
            entry_info["exit_fills"].append(
                {
                    "timestamp": fill_timestamp,
                    "price": fill.fill_price,
                    "quantity": fill.quantity,
                    "commission": fill.commission,
                    "slippage": fill.slippage,
                    "exit_reason": exit_reason,
                }
            )
            pnl = (fill.fill_price - position.avg_entry_price) * min(fill.quantity, position.quantity)
            position.realized_pnl += pnl
            self._portfolio.cash += fill.fill_price * min(fill.quantity, position.quantity)
            if fill.quantity >= position.quantity:
                entry_info = self._open_positions.pop(fill.symbol, entry_info)
                exit_fills = entry_info.get("exit_fills", [])
                gross_exit = sum(item["price"] * item["quantity"] for item in exit_fills)
                exit_quantity = sum(item["quantity"] for item in exit_fills)
                total_commission = float(entry_info.get("total_commission", fill.commission))
                total_slippage = float(entry_info.get("total_slippage", fill.slippage))
                entry_quantity = float(entry_info.get("quantity", position.quantity))
                entry_price = float(entry_info.get("price", position.avg_entry_price))
                weighted_exit_price = gross_exit / max(exit_quantity, 1.0)
                total_pnl = gross_exit - (entry_price * entry_quantity) - total_commission
                entry_timestamp = entry_info.get("timestamp")
                hold_minutes = None
                if entry_timestamp is not None:
                    hold_minutes = max(int((fill_timestamp - entry_timestamp).total_seconds() // 60), 0)
                self._completed_trades.append(TradeRecord(
                    symbol=fill.symbol,
                    entry_date=entry_info.get("date", fill_timestamp.date()),
                    exit_date=fill_timestamp.date(),
                    entry_timestamp=entry_timestamp,
                    exit_timestamp=fill_timestamp,
                    action="long",
                    quantity=entry_quantity,
                    entry_price=entry_price,
                    exit_price=weighted_exit_price,
                    pnl=total_pnl,
                    pnl_pct=total_pnl / max(entry_price * entry_quantity, 1.0),
                    hold_period=max((fill_timestamp.date() - entry_info.get("date", fill_timestamp.date())).days, 0),
                    hold_minutes=hold_minutes,
                    slippage=total_slippage,
                    commission=total_commission,
                    exit_reason=exit_reason,
                    metadata={
                        "plan": entry_info.get("plan_metadata", {}),
                        "stop_price": entry_info.get("stop_price"),
                        "targets": entry_info.get("targets", []),
                        "exit_fills": exit_fills,
                    },
                ))
                position.quantity = 0.0
                position.avg_entry_price = 0.0
            else:
                position.quantity -= fill.quantity
        position.market_value = position.quantity * fill.fill_price

    def _append_candidate_trace(self, bar: BarData | None, evaluation: CandidateEvaluation) -> None:
        if bar is None:
            return
        blocked_by = next((gate.name for gate in evaluation.gates if not gate.passed), None)
        order = OrderDecision(action=evaluation.planned_action, blocked_by=blocked_by)
        gates = [
            GateResult(
                gate_name=gate.name,
                passed=gate.passed,
                reason=gate.reason,
                value=gate.value,
                threshold=gate.threshold,
                metadata=gate.metadata,
            )
            for gate in evaluation.gates
        ]
        self._traces.append(DecisionTrace(
            backtest_id=self.backtest_id,
            date=bar.session_date,
            timestamp=bar.timestamp,
            symbol=bar.symbol,
            bar_open=bar.open,
            bar_high=bar.high,
            bar_low=bar.low,
            bar_close=bar.close,
            bar_volume=bar.volume,
            gates=gates,
            order=order,
            portfolio_state=self._portfolio.to_dict(),
            indicators=evaluation.indicators,
            timestamp_ns=time.time_ns(),
            trace_type="screen",
            metadata=evaluation.metadata,
        ))

    def _append_runtime_trace(
        self,
        bar: BarData,
        action: str,
        trace_type: str,
        gates: list[GateResult],
        metadata: dict[str, Any],
        quantity: float | None = None,
        fill: Fill | None = None,
    ) -> None:
        order = OrderDecision(
            action=action,
            quantity=quantity,
            price=bar.close,
            fill_price=fill.fill_price if fill else None,
            fill_quantity=fill.quantity if fill else None,
            slippage=fill.slippage if fill else None,
            commission=fill.commission if fill else None,
        )
        self._traces.append(DecisionTrace(
            backtest_id=self.backtest_id,
            date=bar.session_date,
            timestamp=bar.timestamp,
            symbol=bar.symbol,
            bar_open=bar.open,
            bar_high=bar.high,
            bar_low=bar.low,
            bar_close=bar.close,
            bar_volume=bar.volume,
            gates=gates,
            order=order,
            portfolio_state=self._portfolio.to_dict(),
            indicators={},
            timestamp_ns=time.time_ns(),
            trace_type=trace_type,
            metadata=metadata,
        ))

    def _build_research_payload(self) -> dict[str, Any]:
        screen_records = []
        replay_events = []
        for trace in self._traces:
            if trace.trace_type == "screen":
                screen_records.append({
                    "symbol": trace.symbol,
                    "timestamp": trace.timestamp.isoformat() if trace.timestamp else None,
                    "session_date": trace.date.isoformat(),
                    "planned_action": trace.order.action,
                    "rank": trace.metadata.get("rank"),
                    "gap_pct": trace.metadata.get("gap_pct"),
                    "close_above_yesterday_high": trace.metadata.get("close_above_yesterday_high"),
                    "gates": [gate.to_dict() for gate in trace.gates],
                    "indicators": trace.indicators,
                })
            elif trace.trace_type in {"entry", "exit"}:
                replay_events.append({
                    "symbol": trace.symbol,
                    "timestamp": trace.timestamp.isoformat() if trace.timestamp else None,
                    "session_date": trace.date.isoformat(),
                    "event_type": trace.metadata.get("reason") or trace.trace_type,
                    "price": trace.order.fill_price or trace.order.price,
                    "quantity": trace.order.fill_quantity or trace.order.quantity,
                    "metadata": trace.metadata,
                })

        candidate_days: dict[str, list[dict[str, Any]]] = {}
        for record in screen_records:
            candidate_days.setdefault(record["session_date"], []).append(record)

        completed = max(len(self._completed_trades), 1)
        replay_labels = [event["event_type"] for event in replay_events]
        summary = {
            "candidate_count": len(screen_records),
            "selected_count": sum(1 for record in screen_records if record["planned_action"] == "buy"),
            "selection_rate": 0.0,
            "first_target_hit_rate": replay_labels.count("primary") / completed,
            "full_target_hit_rate": sum(1 for trade in self._completed_trades if trade.pnl > 0) / completed,
            "stop_rate": replay_labels.count("stop_loss") / completed,
            "session_close_rate": replay_labels.count("session_close") / completed,
            "expectancy_by_weekday": self._expectancy_by_weekday(),
            "expectancy_by_regime": self._expectancy_by_regime(screen_records),
        }
        if summary["candidate_count"] > 0:
            summary["selection_rate"] = summary["selected_count"] / summary["candidate_count"]

        return {
            "summary": summary,
            "candidate_days": [
                {"session_date": session_date, "candidates": records}
                for session_date, records in sorted(candidate_days.items())
            ],
            "replay_events": replay_events,
            "universe_bias_flags": self.config.metadata.get("universe_bias_flags", {}),
        }

    def _expectancy_by_weekday(self) -> list[dict[str, Any]]:
        grouped: dict[str, list[float]] = {}
        for trade in self._completed_trades:
            weekday = trade.entry_date.strftime("%A")
            grouped.setdefault(weekday, []).append(trade.pnl)
        return [
            {"weekday": weekday, "expectancy": sum(values) / len(values), "count": len(values)}
            for weekday, values in sorted(grouped.items())
        ]

    def _expectancy_by_regime(self, screen_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        lookup = {
            (record["symbol"], record["session_date"]): record
            for record in screen_records
        }
        grouped: dict[str, list[float]] = {}
        for trade in self._completed_trades:
            record = lookup.get((trade.symbol, trade.entry_date.isoformat()))
            regime = "above_yesterday_high" if record and record.get("close_above_yesterday_high") else "range_break"
            grouped.setdefault(regime, []).append(trade.pnl)
        return [
            {"regime": regime, "expectancy": sum(values) / len(values), "count": len(values)}
            for regime, values in sorted(grouped.items())
        ]


def _bar_to_snapshot(bar: BarData) -> dict[str, Any]:
    return {
        "timestamp": bar.timestamp,
        "session_date": bar.session_date,
        "open": bar.open,
        "high": bar.high,
        "low": bar.low,
        "close": bar.close,
        "volume": bar.volume,
    }


def _create_fill(
    execution_engine,
    bar: BarData,
    action: OrderAction,
    quantity: float,
    base_price: float,
    clamp_to_bar: bool = True,
) -> Fill:
    slippage = execution_engine.slippage_model.compute_slippage(
        price=base_price,
        quantity=quantity,
        volume=bar.volume,
        action=action.value,
    )
    fill_price = base_price + slippage if action == OrderAction.BUY else base_price - slippage
    if clamp_to_bar:
        fill_price = max(bar.low, min(bar.high, fill_price))
    commission = execution_engine.fee_model.compute_fee(price=fill_price, quantity=quantity)
    return Fill(
        symbol=bar.symbol,
        action=action,
        quantity=quantity,
        fill_price=fill_price,
        slippage=slippage,
        commission=commission,
        timestamp=bar.timestamp,
    )
