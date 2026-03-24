"""Timestamp-aware event-driven engine for explicit intraday trade plans."""

from __future__ import annotations

import math
import time as clock
from collections import defaultdict
from datetime import date, datetime, time
from typing import Any

import polars as pl

from app.services.universe_service import UniverseService
from engine.simulation.base import BacktestResult, BaseEngine
from engine.strategy.execution import ExecutionEngine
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
from engine.types import BacktestConfig, PortfolioState, TradeRecord


def _parse_clock(raw: str) -> time:
    hours, minutes = raw.split(":")
    return time(int(hours), int(minutes))


class IntradayEventDrivenEngine(BaseEngine):
    """Backtest engine for strategies that emit timestamped trade plans."""

    def __init__(
        self,
        config: BacktestConfig,
        strategy: BaseStrategy,
        backtest_id: str = "default",
    ):
        super().__init__(config, strategy, backtest_id)
        self.execution_engine = ExecutionEngine.from_config(config)
        self.universe_service = UniverseService()
        self._portfolio = PortfolioState(cash=config.initial_capital, equity=config.initial_capital)
        self._position_entries: dict[str, dict[str, Any]] = {}
        self._active_brackets: dict[str, BracketState] = {}
        self._pending_plans: dict[datetime, list[TradePlan]] = defaultdict(list)
        self._equity_curve: list[dict[str, Any]] = []
        self._portfolio_series: list[dict[str, Any]] = []
        self._completed_trades: list[TradeRecord] = []
        self._traces: list[DecisionTrace] = []
        self._candidate_records: list[dict[str, Any]] = []
        self._replay_events: list[dict[str, Any]] = []
        self._universe_flags: dict[str, dict[str, bool]] = {}

    def run(self, data: pl.DataFrame) -> BacktestResult:
        start_time = clock.time()
        prepared = self._prepare_data(data)
        if prepared.is_empty():
            return BacktestResult(backtest_id=self.backtest_id, config=self.config)

        timestamps = prepared["timestamp"].unique().sort().to_list()
        indicators = self.strategy.compute_indicators(prepared)
        total_bars = len(timestamps)

        for bar_idx, current_timestamp in enumerate(timestamps):
            if self._cancelled:
                break

            current_frame = prepared.filter(pl.col("timestamp") == current_timestamp)
            session_date = current_timestamp.date()

            if session_date < self.config.start_date or session_date > self.config.end_date:
                continue

            self._process_entries(current_timestamp, current_frame)
            self._process_active_brackets(current_timestamp, current_frame)
            self._evaluate_candidates(prepared, indicators, current_timestamp, bar_idx, current_frame)
            self._mark_to_market(current_timestamp, current_frame)

            if bar_idx % max(1, total_bars // 100) == 0:
                self.report_progress((bar_idx + 1) / total_bars, f"Processing {current_timestamp}...")

        execution_time = clock.time() - start_time
        traces_df = TraceWriter.traces_to_dataframe(self._traces)
        result = BacktestResult(
            backtest_id=self.backtest_id,
            config=self.config,
            equity_curve=self._equity_curve,
            trades=self._completed_trades,
            portfolio_series=self._portfolio_series,
            total_bars_processed=total_bars,
            execution_time_seconds=execution_time,
            traces_df=traces_df,
            portfolio_df=pl.DataFrame(self._portfolio_series) if self._portfolio_series else None,
        )
        result.trades_df = self._build_trades_frame()
        result.metrics = {"intraday_research": self._build_research_payload()}
        self.report_progress(1.0, "Intraday backtest complete")
        return result

    def _prepare_data(self, data: pl.DataFrame) -> pl.DataFrame:
        if data.is_empty():
            return data
        if "timestamp" not in data.columns:
            data = data.with_columns(pl.col("date").cast(pl.Datetime).alias("timestamp"))
        if "session_date" not in data.columns:
            data = data.with_columns(pl.col("timestamp").dt.date().alias("session_date"))
        if "date" not in data.columns:
            data = data.with_columns(pl.col("session_date").alias("date"))
        return data.sort(["timestamp", "symbol"])

    def _evaluate_candidates(
        self,
        data: pl.DataFrame,
        indicators: dict[str, Any],
        current_timestamp: datetime,
        bar_idx: int,
        current_frame: pl.DataFrame,
    ) -> None:
        evaluation_time = getattr(self.strategy, "evaluation_time", "09:40")
        if current_timestamp.time() != _parse_clock(evaluation_time):
            return

        session_date = current_timestamp.date()
        universe, universe_metadata = self._resolve_universe(session_date)
        reference_data = self._build_reference_data(data, indicators, current_timestamp, universe)
        if not reference_data["ranked_candidates"]:
            return

        strategy_data = StrategyData(
            ohlcv=data,
            indicators=indicators,
            current_date=session_date,
            current_bar_idx=bar_idx,
            current_timestamp=current_timestamp,
            session_date=session_date,
            current_bar_snapshot={row["symbol"]: row for row in current_frame.to_dicts()},
            reference_data=reference_data,
            universe_metadata=universe_metadata,
            all_ohlcv=data,
        )
        plan_frame = self.strategy.generate_trade_plans(strategy_data)

        selected_symbols = {plan.symbol for plan in plan_frame.plans}
        for evaluation in plan_frame.evaluations:
            if evaluation.symbol in self._active_brackets or evaluation.symbol in self._position_entries:
                evaluation.planned_action = "block"
                evaluation.gates.append(
                    CandidateGate(
                        name="one_trade_per_session",
                        passed=False,
                        reason="A trade for this symbol is already active or was already opened this session",
                    )
                )

            if evaluation.planned_action == "buy" and evaluation.symbol not in selected_symbols:
                evaluation.planned_action = "block"

            self._candidate_records.append(self._serialize_evaluation(evaluation))
            self._traces.append(self._evaluation_to_trace(evaluation, strategy_data.current_bar_snapshot.get(evaluation.symbol)))

        for plan in plan_frame.plans:
            if plan.symbol in self._active_brackets or plan.symbol in self._position_entries:
                continue
            self._pending_plans[plan.activation_timestamp].append(plan)

    def _resolve_universe(self, session_date: date) -> tuple[set[str], dict[str, Any]]:
        if self.config.universe_mode == "snapshot" and self.config.universe_name:
            lookup = self.universe_service.resolve(self.config.universe_name, session_date)
            self._universe_flags[session_date.isoformat()] = {
                "fallback_used": lookup.effective_date != session_date,
                "survivorship_bias_flag": lookup.survivorship_bias,
            }
            return set(lookup.symbols), {
                "universe_name": lookup.name,
                "effective_date": lookup.effective_date.isoformat(),
                "fallback_used": lookup.effective_date != session_date,
                "survivorship_bias_flag": lookup.survivorship_bias,
            }
        return set(self.config.symbols), {
            "universe_name": "static",
            "effective_date": session_date.isoformat(),
            "fallback_used": False,
            "survivorship_bias_flag": False,
        }

    def _build_reference_data(
        self,
        data: pl.DataFrame,
        indicators: dict[str, Any],
        current_timestamp: datetime,
        universe: set[str],
    ) -> dict[str, Any]:
        session_date = current_timestamp.date()
        session_data = data.filter(pl.col("session_date") == session_date)
        prior_sessions = sorted(value for value in data["session_date"].unique().to_list() if value < session_date)
        previous_session_date = prior_sessions[-1] if prior_sessions else None
        previous_session_data = (
            data.filter(pl.col("session_date") == previous_session_date)
            if previous_session_date is not None
            else pl.DataFrame()
        )
        ranked_candidates: list[dict[str, Any]] = []
        candidate_context: dict[str, Any] = {}
        overnight_start = _parse_clock(getattr(self.strategy, "overnight_session_start", "04:00"))
        overnight_end = _parse_clock(getattr(self.strategy, "overnight_session_end", "09:29"))

        for symbol in sorted(universe):
            symbol_session = session_data.filter(pl.col("symbol") == symbol).sort("timestamp")
            symbol_prev = previous_session_data.filter(pl.col("symbol") == symbol).sort("timestamp")
            if symbol_session.is_empty() or symbol_prev.is_empty():
                continue

            prev_regular = symbol_prev.filter(
                (pl.col("timestamp").dt.time() >= _parse_clock(self.config.session_start))
                & (pl.col("timestamp").dt.time() <= _parse_clock("15:55"))
            )
            if prev_regular.is_empty():
                continue

            overnight = symbol_session.filter(
                (pl.col("timestamp").dt.time() >= overnight_start)
                & (pl.col("timestamp").dt.time() <= overnight_end)
            )
            if overnight.is_empty():
                continue

            bars = {}
            missing_bar = False
            for key in ("09:25", "09:30", "09:35", "09:40", "09:45"):
                bar = symbol_session.filter(pl.col("timestamp").dt.time() == _parse_clock(key))
                if bar.is_empty():
                    missing_bar = True
                    break
                bars[key] = bar.row(0, named=True)
            if missing_bar:
                continue

            prev_close = float(prev_regular.row(-1, named=True)["close"])
            open_930 = float(bars["09:30"]["open"])
            gap_pct = (open_930 - prev_close) / prev_close if prev_close > 0 else -1.0

            symbol_indicators = indicators.get(symbol, {})
            ema_map = symbol_indicators.get("ema_200", {})
            median_map = symbol_indicators.get("median_body_20", {})
            candidate_context[symbol] = {
                "bars": bars,
                "previous_session": {
                    "date": previous_session_date.isoformat() if previous_session_date else None,
                    "high": float(prev_regular["high"].max()),
                    "low": float(prev_regular["low"].min()),
                    "close": prev_close,
                },
                "overnight": {"high": float(overnight["high"].max())},
                "ema_200": ema_map.get(bars["09:30"]["timestamp"]),
                "median_body_20": median_map.get(bars["09:30"]["timestamp"]),
                "entry_bar": bars["09:45"],
            }
            ranked_candidates.append(
                {
                    "symbol": symbol,
                    "gap_pct": gap_pct,
                    "close_above_yesterday_high": float(bars["09:30"]["close"]) > float(prev_regular["high"].max()),
                }
            )

        ranked_candidates.sort(key=lambda row: row["gap_pct"], reverse=True)
        for rank, row in enumerate(ranked_candidates, start=1):
            row["rank"] = rank

        return {
            "ranked_candidates": ranked_candidates,
            "candidate_context": candidate_context,
            "session_date": session_date.isoformat(),
        }

    def _process_entries(self, current_timestamp: datetime, current_frame: pl.DataFrame) -> None:
        plans = self._pending_plans.pop(current_timestamp, [])
        if not plans:
            return

        bar_lookup = {row["symbol"]: row for row in current_frame.to_dicts()}
        for plan in plans:
            row = bar_lookup.get(plan.symbol)
            if row is None:
                continue

            entry_price = float(row["open"])
            primary_target = plan.targets[0].price if plan.targets else entry_price
            target_distance = primary_target - entry_price
            risk_per_share = target_distance / max(plan.reward_to_risk, 1e-9)
            quantity = math.floor(plan.risk_budget / risk_per_share) if risk_per_share > 0 else 0
            if quantity <= 0:
                continue

            fill_price, slippage, commission = self._apply_fill_price(entry_price, row, quantity, "buy")
            stop_price = fill_price - risk_per_share
            target_quantities = self._allocate_target_quantities(quantity, plan.targets)
            bracket = BracketState(
                plan=plan,
                quantity=float(quantity),
                remaining_quantity=float(quantity),
                entry_price=fill_price,
                stop_price=stop_price,
                status="open",
                entry_timestamp=current_timestamp,
                metadata={
                    "entry_commission": commission,
                    "entry_slippage": slippage,
                    "fills": [],
                    "target_quantities": target_quantities,
                },
            )

            position = self._portfolio.get_position(plan.symbol)
            position.quantity += quantity
            position.avg_entry_price = fill_price
            self._portfolio.cash -= fill_price * quantity + commission
            self._position_entries[plan.symbol] = {
                "timestamp": current_timestamp,
                "price": fill_price,
                "quantity": quantity,
                "metadata": dict(plan.metadata),
            }
            self._active_brackets[plan.symbol] = bracket
            self._record_replay_event(plan.symbol, current_timestamp, "entry", fill_price, quantity, dict(plan.metadata))

    def _process_active_brackets(self, current_timestamp: datetime, current_frame: pl.DataFrame) -> None:
        if not self._active_brackets:
            return

        bar_lookup = {row["symbol"]: row for row in current_frame.to_dicts()}
        closing_symbols: list[str] = []

        for symbol, bracket in list(self._active_brackets.items()):
            row = bar_lookup.get(symbol)
            if row is None or bracket.status != "open":
                continue

            stop_price = float(bracket.stop_price or -1e9)
            stop_hit = float(row["low"]) <= stop_price
            target_hits = [target for target in bracket.plan.targets if target.label not in bracket.completed_targets and float(row["high"]) >= float(target.price)]

            if stop_hit and target_hits:
                self._exit_position(symbol, bracket, current_timestamp, stop_price, row, "stop")
                closing_symbols.append(symbol)
                continue
            if stop_hit:
                self._exit_position(symbol, bracket, current_timestamp, stop_price, row, "stop")
                closing_symbols.append(symbol)
                continue

            for target in target_hits:
                quantity = bracket.metadata["target_quantities"].get(target.label, 0.0)
                quantity = min(quantity, bracket.remaining_quantity)
                if quantity <= 0:
                    bracket.completed_targets.append(target.label)
                    continue
                self._exit_position(symbol, bracket, current_timestamp, float(target.price), row, target.label, quantity)
                bracket.completed_targets.append(target.label)
                if bracket.remaining_quantity <= 0:
                    closing_symbols.append(symbol)
                    break

            if symbol in closing_symbols:
                continue

            if current_timestamp.time() == _parse_clock("15:55") and bracket.plan.session_close_exit:
                self._exit_position(symbol, bracket, current_timestamp, float(row["close"]), row, "session_close")
                closing_symbols.append(symbol)

        for symbol in closing_symbols:
            self._finalize_trade(symbol, current_timestamp)

    def _exit_position(
        self,
        symbol: str,
        bracket: BracketState,
        current_timestamp: datetime,
        base_price: float,
        row: dict[str, Any],
        label: str,
        quantity: float | None = None,
    ) -> None:
        sell_quantity = float(quantity or bracket.remaining_quantity)
        if sell_quantity <= 0:
            return

        fill_price, slippage, commission = self._apply_fill_price(base_price, row, sell_quantity, "sell")
        bracket.remaining_quantity -= sell_quantity
        self._portfolio.cash += fill_price * sell_quantity - commission
        position = self._portfolio.get_position(symbol)
        position.quantity = max(position.quantity - sell_quantity, 0.0)
        if position.quantity == 0:
            position.avg_entry_price = 0.0
        position.market_value = position.quantity * float(row["close"])

        bracket.metadata["fills"].append(
            {
                "label": label,
                "timestamp": current_timestamp,
                "quantity": sell_quantity,
                "fill_price": fill_price,
                "slippage": slippage,
                "commission": commission,
            }
        )
        self._record_replay_event(symbol, current_timestamp, label, fill_price, sell_quantity, bracket.plan.metadata)

    def _finalize_trade(self, symbol: str, current_timestamp: datetime) -> None:
        bracket = self._active_brackets.pop(symbol, None)
        entry = self._position_entries.pop(symbol, None)
        if bracket is None or entry is None:
            return

        fills = bracket.metadata.get("fills", [])
        if not fills:
            return

        total_quantity = float(entry["quantity"])
        gross_exit = sum(fill["fill_price"] * fill["quantity"] for fill in fills)
        exit_quantity = sum(fill["quantity"] for fill in fills)
        exit_price = gross_exit / max(exit_quantity, 1.0)
        total_commission = float(bracket.metadata.get("entry_commission", 0.0)) + sum(fill["commission"] for fill in fills)
        total_slippage = float(bracket.metadata.get("entry_slippage", 0.0)) + sum(fill["slippage"] for fill in fills)
        pnl = sum((fill["fill_price"] - entry["price"]) * fill["quantity"] for fill in fills) - total_commission
        self._completed_trades.append(TradeRecord(
            symbol=symbol,
            entry_date=entry["timestamp"].date(),
            exit_date=current_timestamp.date(),
            entry_timestamp=entry["timestamp"],
            exit_timestamp=current_timestamp,
            action="long",
            quantity=total_quantity,
            entry_price=float(entry["price"]),
            exit_price=float(exit_price),
            pnl=float(pnl),
            pnl_pct=float(pnl / max(entry["price"] * total_quantity, 1.0)),
            hold_period=max((current_timestamp.date() - entry["timestamp"].date()).days, 0),
            slippage=float(total_slippage),
            commission=float(total_commission),
            exit_reason=fills[-1]["label"],
        ))

    def _mark_to_market(self, current_timestamp: datetime, current_frame: pl.DataFrame) -> None:
        current_prices = {row["symbol"]: float(row["close"]) for row in current_frame.to_dicts()}
        for symbol, position in self._portfolio.positions.items():
            if symbol in current_prices:
                position.market_value = position.quantity * current_prices[symbol]
                position.unrealized_pnl = (current_prices[symbol] - position.avg_entry_price) * position.quantity

        self._portfolio.timestamp = current_timestamp
        self._portfolio.equity = self._portfolio.cash + sum(position.market_value for position in self._portfolio.positions.values())
        self._equity_curve.append({"date": current_timestamp.date(), "timestamp": current_timestamp, "equity": self._portfolio.equity, "cash": self._portfolio.cash})
        self._portfolio_series.append({"date": current_timestamp.date(), "timestamp": current_timestamp, **self._portfolio.to_dict()})

    def _apply_fill_price(self, base_price: float, bar: dict[str, Any], quantity: float, action: str) -> tuple[float, float, float]:
        slippage = self.execution_engine.slippage_model.compute_slippage(
            price=base_price,
            quantity=quantity,
            volume=int(bar["volume"]),
            action=action,
        )
        fill_price = base_price + slippage if action == "buy" else base_price - slippage
        fill_price = max(float(bar["low"]), min(float(bar["high"]), fill_price))
        commission = self.execution_engine.fee_model.compute_fee(price=fill_price, quantity=quantity)
        return fill_price, slippage, commission

    @staticmethod
    def _allocate_target_quantities(quantity: int, targets: list[Any]) -> dict[str, float]:
        allocations: dict[str, float] = {}
        assigned = 0
        for idx, target in enumerate(targets):
            if idx == len(targets) - 1:
                allocations[target.label] = float(quantity - assigned)
                break
            target_quantity = math.floor(quantity * target.quantity_pct)
            assigned += target_quantity
            allocations[target.label] = float(target_quantity)
        return allocations

    def _evaluation_to_trace(self, evaluation: CandidateEvaluation, bar: dict[str, Any] | None) -> DecisionTrace:
        bar = bar or {"open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0, "volume": 0}
        order = OrderDecision(action="buy" if evaluation.planned_action == "buy" else "block", blocked_by=self._blocked_by(evaluation.gates))
        return DecisionTrace(
            backtest_id=self.backtest_id,
            date=evaluation.timestamp.date(),
            timestamp=evaluation.timestamp,
            symbol=evaluation.symbol,
            bar_open=float(bar["open"]),
            bar_high=float(bar["high"]),
            bar_low=float(bar["low"]),
            bar_close=float(bar["close"]),
            bar_volume=int(bar["volume"]),
            gates=[self._candidate_gate_to_trace(gate) for gate in evaluation.gates],
            order=order,
            portfolio_state=self._portfolio.to_dict(),
            indicators=evaluation.indicators,
            timestamp_ns=int(evaluation.timestamp.timestamp() * 1_000_000_000),
            trace_type="screen",
            metadata=evaluation.metadata,
        )

    @staticmethod
    def _candidate_gate_to_trace(gate: CandidateGate) -> GateResult:
        return GateResult(
            gate_name=gate.name,
            passed=gate.passed,
            reason=gate.reason,
            value=gate.value,
            threshold=gate.threshold,
            metadata=gate.metadata,
        )

    @staticmethod
    def _blocked_by(gates: list[CandidateGate]) -> str | None:
        for gate in gates:
            if not gate.passed:
                return gate.name
        return None

    def _serialize_evaluation(self, evaluation: CandidateEvaluation) -> dict[str, Any]:
        return {
            "symbol": evaluation.symbol,
            "timestamp": evaluation.timestamp.isoformat(),
            "session_date": evaluation.timestamp.date().isoformat(),
            "planned_action": evaluation.planned_action,
            "rank": evaluation.metadata.get("rank"),
            "gap_pct": evaluation.metadata.get("gap_pct"),
            "close_above_yesterday_high": evaluation.metadata.get("close_above_yesterday_high"),
            "gates": [
                {
                    "name": gate.name,
                    "passed": gate.passed,
                    "reason": gate.reason,
                    "value": gate.value,
                    "threshold": gate.threshold,
                    "metadata": gate.metadata,
                }
                for gate in evaluation.gates
            ],
            "indicators": evaluation.indicators,
        }

    def _record_replay_event(
        self,
        symbol: str,
        timestamp: datetime,
        event_type: str,
        price: float,
        quantity: float,
        metadata: dict[str, Any],
    ) -> None:
        self._replay_events.append(
            {
                "symbol": symbol,
                "timestamp": timestamp.isoformat(),
                "session_date": timestamp.date().isoformat(),
                "event_type": event_type,
                "price": price,
                "quantity": quantity,
                "metadata": metadata,
            }
        )

    def _build_research_payload(self) -> dict[str, Any]:
        candidate_days: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in self._candidate_records:
            candidate_days[record["session_date"]].append(record)

        summary = {
            "candidate_count": len(self._candidate_records),
            "selected_count": sum(1 for record in self._candidate_records if record["planned_action"] == "buy"),
            "selection_rate": 0.0,
            "first_target_hit_rate": 0.0,
            "full_target_hit_rate": 0.0,
            "stop_rate": 0.0,
            "session_close_rate": 0.0,
            "expectancy_by_weekday": self._expectancy_by_weekday(),
            "expectancy_by_regime": self._expectancy_by_regime(),
        }
        if summary["candidate_count"] > 0:
            summary["selection_rate"] = summary["selected_count"] / summary["candidate_count"]

        replay_labels = [event["event_type"] for event in self._replay_events]
        completed = max(len(self._completed_trades), 1)
        summary["first_target_hit_rate"] = replay_labels.count("primary") / completed
        summary["full_target_hit_rate"] = sum(1 for trade in self._completed_trades if trade.exit_price > trade.entry_price) / completed
        summary["stop_rate"] = replay_labels.count("stop") / completed
        summary["session_close_rate"] = replay_labels.count("session_close") / completed

        return {
            "summary": summary,
            "candidate_days": [{"session_date": session_date, "candidates": records} for session_date, records in sorted(candidate_days.items())],
            "replay_events": self._replay_events,
            "universe_flags": self._universe_flags,
        }

    def _expectancy_by_weekday(self) -> list[dict[str, Any]]:
        grouped: dict[str, list[float]] = defaultdict(list)
        for trade in self._completed_trades:
            grouped[trade.entry_date.strftime("%A")].append(trade.pnl)
        return [{"weekday": weekday, "expectancy": sum(values) / len(values), "count": len(values)} for weekday, values in sorted(grouped.items())]

    def _expectancy_by_regime(self) -> list[dict[str, Any]]:
        grouped: dict[str, list[float]] = defaultdict(list)
        by_symbol_and_date = {(record["symbol"], record["session_date"]): record for record in self._candidate_records}
        for trade in self._completed_trades:
            record = by_symbol_and_date.get((trade.symbol, trade.entry_date.isoformat()))
            regime = "above_yesterday_high" if record and record.get("close_above_yesterday_high") else "range_break"
            grouped[regime].append(trade.pnl)
        return [{"regime": regime, "expectancy": sum(values) / len(values), "count": len(values)} for regime, values in sorted(grouped.items())]

    def _build_trades_frame(self) -> pl.DataFrame:
        if not self._completed_trades:
            return pl.DataFrame()
        return pl.DataFrame([
            {
                "symbol": trade.symbol,
                "entry_date": trade.entry_date,
                "exit_date": trade.exit_date,
                "entry_timestamp": trade.entry_timestamp,
                "exit_timestamp": trade.exit_timestamp,
                "action": trade.action,
                "quantity": trade.quantity,
                "entry_price": trade.entry_price,
                "exit_price": trade.exit_price,
                "pnl": trade.pnl,
                "pnl_pct": trade.pnl_pct,
                "hold_period": trade.hold_period,
                "slippage": trade.slippage,
                "commission": trade.commission,
                "exit_reason": trade.exit_reason,
            }
            for trade in self._completed_trades
        ])
