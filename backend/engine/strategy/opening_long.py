"""Concrete intraday strategy for the Nasdaq-100 opening long setup."""

from __future__ import annotations

from datetime import time
from statistics import median
from typing import Any

import polars as pl

from engine.strategy.ir import (
    BaseStrategy,
    CandidateEvaluation,
    CandidateGate,
    PlanTarget,
    SignalFrame,
    StrategyData,
    TradePlan,
    TradePlanFrame,
)


def _time_value(raw: str) -> time:
    hours, minutes = raw.split(":")
    return time(int(hours), int(minutes))


class OpeningLong5mNasdaq100(BaseStrategy):
    """Mechanical 5-minute opening long strategy for Nasdaq-100 names."""

    timeframe: str = "5m"
    timezone: str = "America/New_York"
    overnight_session_start: str = "04:00"
    overnight_session_end: str = "09:29"
    ranking_time: str = "09:30"
    evaluation_time: str = "09:35"
    entry_time: str = "09:40"
    session_close_time: str = "10:30"
    reference_session_end_time: str = "15:55"
    universe_name: str = "nasdaq100"
    ranking_top_n: int = 10
    max_setups_per_day: int = 4
    ema_period: int = 200
    displacement_body_ratio: float = 0.85
    displacement_body_multiplier: float = 1.5
    candle3_body_fraction: float = 0.5
    retracement_floor_fraction: float = 0.70
    yesterday_range_floor: float = 0.50
    split_target_floor: float = 0.80
    fixed_risk_dollars: float = 100.0
    reward_to_risk: float = 1.0
    require_retracement_confirmation: bool = False
    warmup_period: int = 200

    def generate_signals(self, data: StrategyData):
        return SignalFrame(signal={})

    def generate_trade_plans(self, data: StrategyData) -> TradePlanFrame:
        """Evaluate the opening setup once the configured evaluation bar is complete."""
        if data.current_timestamp is None or data.current_timestamp.time() != _time_value(self.evaluation_time):
            return TradePlanFrame()

        market_data = data.all_ohlcv if data.all_ohlcv is not None else data.ohlcv
        if market_data.is_empty() or data.session_date is None:
            return TradePlanFrame()

        universe_symbols = [
            symbol.upper()
            for symbol in data.universe_metadata.get("symbols", [])
            if isinstance(symbol, str)
        ]
        if not universe_symbols:
            universe_symbols = sorted(market_data["symbol"].unique().to_list())

        ranked_candidates, candidate_context = self._build_candidate_context(
            market_data=market_data,
            indicators=data.indicators,
            session_date=data.session_date,
            universe_symbols=universe_symbols,
        )
        selected_plans: list[tuple[TradePlan, CandidateEvaluation]] = []
        evaluations: list[CandidateEvaluation] = []

        for ranked in ranked_candidates[: self.ranking_top_n]:
            symbol = str(ranked["symbol"])
            context = candidate_context.get(symbol)
            if context is None:
                continue
            evaluation = self._evaluate_candidate(symbol, ranked, context, data)
            evaluations.append(evaluation)
            if evaluation.planned_action == "buy":
                plan = self._build_trade_plan(symbol, ranked, context, data)
                if plan is not None:
                    selected_plans.append((plan, evaluation))

        selected_plans.sort(
            key=lambda item: (
                0 if item[1].metadata.get("close_above_yesterday_high") else 1,
                -float(item[1].metadata.get("gap_pct", 0.0)),
            )
        )

        plans: list[TradePlan] = []
        allowed_symbols = {plan.symbol for plan, _ in selected_plans[: self.max_setups_per_day]}

        for plan, evaluation in selected_plans:
            if plan.symbol in allowed_symbols:
                plans.append(plan)
                continue
            evaluation.planned_action = "block"
            evaluation.gates.append(
                CandidateGate(
                    name="selection_cap",
                    passed=False,
                    reason=f"Qualified but exceeded max_setups_per_day={self.max_setups_per_day}",
                    threshold=float(self.max_setups_per_day),
                )
            )

        return TradePlanFrame(plans=plans, evaluations=evaluations)

    def _evaluate_candidate(
        self,
        symbol: str,
        ranked: dict[str, Any],
        context: dict[str, Any],
        data: StrategyData,
    ) -> CandidateEvaluation:
        bars = context["bars"]
        previous_session = context["previous_session"]
        overnight = context["overnight"]
        ema_200_raw = context.get("ema_200")
        median_body_20_raw = context.get("median_body_20")
        ema_200 = float(ema_200_raw or 0.0)
        median_body_20 = float(median_body_20_raw or 0.0)

        candle_925 = bars["09:25"]
        candle_930 = bars["09:30"]
        candle_935 = bars["09:35"]
        candle_940 = bars.get("09:40")

        candidate = CandidateEvaluation(
            symbol=symbol,
            timestamp=data.current_timestamp,
            planned_action="block",
            metadata={
                "rank": ranked.get("rank"),
                "gap_pct": ranked.get("gap_pct"),
                "close_above_yesterday_high": ranked.get("close_above_yesterday_high"),
                "session_date": data.session_date.isoformat() if data.session_date else None,
            },
            indicators={"ema_200": ema_200, "median_body_20": median_body_20},
        )

        yesterday_high = float(previous_session["high"])
        yesterday_low = float(previous_session["low"])
        yesterday_range = max(yesterday_high - yesterday_low, 0.0)
        yesterday_midpoint = yesterday_low + yesterday_range * self.yesterday_range_floor
        overnight_high = float(overnight["high"])
        candle2_body = self._body(candle_930)
        candle2_range = self._range(candle_930)
        candle3_body = self._body(candle_935)
        retracement_floor = float(candle_930["low"]) + candle2_range * self.retracement_floor_fraction

        gates = [
            self._gate(
                "rank_top_n",
                ranked.get("rank", self.ranking_top_n + 1) <= self.ranking_top_n,
                f"Ranked #{ranked.get('rank')} in the opening gap scan",
                value=float(ranked.get("rank", 0)),
                threshold=float(self.ranking_top_n),
            ),
            self._gate(
                "ema_200_filter",
                ema_200_raw is not None and float(candle_930["close"]) > ema_200,
                f"09:30 close {'above' if float(candle_930['close']) > ema_200 else 'below'} EMA-200",
                value=float(candle_930["close"]),
                threshold=ema_200,
            ),
            self._gate(
                "overnight_high",
                float(candle_930["close"]) > overnight_high,
                f"09:30 close {'cleared' if float(candle_930['close']) > overnight_high else 'failed'} overnight high",
                value=float(candle_930["close"]),
                threshold=overnight_high,
            ),
            self._gate(
                "yesterday_level",
                float(candle_930["close"]) > yesterday_high or float(candle_930["close"]) >= yesterday_midpoint,
                "09:30 close satisfied yesterday range requirement",
                value=float(candle_930["close"]),
                threshold=yesterday_high,
                metadata={"midpoint_threshold": yesterday_midpoint},
            ),
            self._gate(
                "bullish_fvg",
                float(candle_925["high"]) < float(candle_935["low"]),
                "Bullish FVG spans the 09:25 / 09:30 / 09:35 candles",
                value=float(candle_935["low"]),
                threshold=float(candle_925["high"]),
            ),
            self._gate(
                "displacement_candle",
                float(candle_930["close"]) > float(candle_930["open"])
                and candle2_range > 0
                and candle2_body / candle2_range >= self.displacement_body_ratio
                and median_body_20_raw is not None
                and median_body_20 > 0
                and candle2_body >= median_body_20 * self.displacement_body_multiplier,
                "09:30 candle passed bullish displacement checks",
                value=candle2_body / candle2_range if candle2_range > 0 else 0.0,
                threshold=self.displacement_body_ratio,
                metadata={"body_multiplier": candle2_body / max(median_body_20, 1e-9)},
            ),
            self._gate(
                "candle3_size",
                float(candle_935["close"]) > float(candle_935["open"])
                and candle3_body <= candle2_body * self.candle3_body_fraction,
                "09:35 candle stayed small and green",
                value=candle3_body,
                threshold=candle2_body * self.candle3_body_fraction,
            ),
            self._gate(
                "entry_schedule",
                self._entry_occurs_after_evaluation(),
                f"Entry is scheduled for the {self.entry_time} bar",
            ),
        ]
        if self.require_retracement_confirmation:
            gates.append(
                self._gate(
                    "candle4_retracement",
                    candle_940 is not None
                    and float(candle_940["close"]) < float(candle_940["open"])
                    and float(candle_940["low"]) >= retracement_floor,
                    "09:40 candle stayed red without breaking the retracement floor",
                    value=float(candle_940["low"]) if candle_940 is not None else None,
                    threshold=retracement_floor,
                )
            )
        candidate.gates.extend(gates)

        if all(gate.passed for gate in candidate.gates):
            candidate.planned_action = "buy"

        return candidate

    def _build_trade_plan(
        self,
        symbol: str,
        ranked: dict[str, Any],
        context: dict[str, Any],
        data: StrategyData,
    ) -> TradePlan | None:
        bars = context["bars"]
        previous_session = context["previous_session"]
        yesterday_high = float(previous_session["high"])
        yesterday_low = float(previous_session["low"])
        yesterday_range = max(yesterday_high - yesterday_low, 0.0)
        candle_930 = bars["09:30"]
        candle_935 = bars["09:35"]
        optional_highs = [float(candle_930["high"]), float(candle_935["high"])]
        if "09:40" in bars:
            optional_highs.append(float(bars["09:40"]["high"]))
        primary_target = max(optional_highs)
        split_mode = (
            float(candle_930["close"]) < yesterday_high
            and yesterday_range > 0
            and (float(candle_930["close"]) - yesterday_low) / yesterday_range >= self.split_target_floor
        )

        targets = [PlanTarget(price=primary_target, quantity_pct=1.0, label="primary")]
        if split_mode and yesterday_high > primary_target:
            targets = [
                PlanTarget(price=primary_target, quantity_pct=0.5, label="primary"),
                PlanTarget(price=yesterday_high, quantity_pct=0.5, label="yesterday_high"),
            ]

        return TradePlan(
            symbol=symbol,
            side="long",
            activation_timestamp=self._activation_timestamp(candle_930["timestamp"]),
            risk_budget=self.fixed_risk_dollars,
            reward_to_risk=self.reward_to_risk,
            targets=targets,
            session_close_exit=True,
            metadata={
                "rank": ranked.get("rank"),
                "gap_pct": ranked.get("gap_pct"),
                "split_mode": split_mode,
                "close_above_yesterday_high": ranked.get("close_above_yesterday_high"),
                "session_date": data.session_date.isoformat() if data.session_date else None,
                "evaluation_time": self.evaluation_time,
                "entry_time": self.entry_time,
                "session_close_time": self.session_close_time,
            },
        )

    def _build_candidate_context(
        self,
        market_data: pl.DataFrame,
        indicators: dict[str, Any],
        session_date,
        universe_symbols: list[str],
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        session_data = market_data.filter(pl.col("session_date") == session_date)
        prior_dates = sorted(value for value in market_data["session_date"].unique().to_list() if value < session_date)
        if not prior_dates:
            return [], {}

        previous_session_date = prior_dates[-1]
        previous_session_data = market_data.filter(pl.col("session_date") == previous_session_date)
        ranked_candidates: list[dict[str, Any]] = []
        candidate_context: dict[str, Any] = {}

        overnight_start = _time_value(self.overnight_session_start)
        overnight_end = _time_value(self.overnight_session_end)
        regular_start = _time_value(self.ranking_time)
        regular_end = _time_value(self.reference_session_end_time)
        required_bars = {"09:25", "09:30", "09:35"}
        if self.require_retracement_confirmation:
            required_bars.add("09:40")

        for symbol in universe_symbols:
            symbol_session = session_data.filter(pl.col("symbol") == symbol).sort("timestamp")
            symbol_prev = previous_session_data.filter(pl.col("symbol") == symbol).sort("timestamp")
            if symbol_session.is_empty() or symbol_prev.is_empty():
                continue

            prev_regular = symbol_prev.filter(
                (pl.col("timestamp").dt.time() >= regular_start)
                & (pl.col("timestamp").dt.time() <= regular_end)
            )
            overnight = symbol_session.filter(
                (pl.col("timestamp").dt.time() >= overnight_start)
                & (pl.col("timestamp").dt.time() <= overnight_end)
            )
            if prev_regular.is_empty() or overnight.is_empty():
                continue

            bars: dict[str, Any] = {}
            missing_bar = False
            for key in sorted(required_bars):
                bar = symbol_session.filter(pl.col("timestamp").dt.time() == _time_value(key))
                if bar.is_empty():
                    missing_bar = True
                    break
                bars[key] = bar.row(0, named=True)
            if missing_bar:
                continue
            if _time_value(self.evaluation_time) >= _time_value("09:40"):
                optional_940 = symbol_session.filter(pl.col("timestamp").dt.time() == _time_value("09:40"))
                if not optional_940.is_empty():
                    bars["09:40"] = optional_940.row(0, named=True)

            prev_close = float(prev_regular.row(-1, named=True)["close"])
            open_930 = float(bars["09:30"]["open"])
            gap_pct = (open_930 - prev_close) / prev_close if prev_close > 0 else -1.0
            ema_200 = self._indicator_value(indicators, symbol, "ema_200", symbol_session, bars["09:30"]["timestamp"])
            median_body_20 = self._median_body_before(symbol_session, bars["09:30"]["timestamp"], 20)

            candidate_context[symbol] = {
                "bars": bars,
                "previous_session": {
                    "date": previous_session_date.isoformat(),
                    "high": float(prev_regular["high"].max()),
                    "low": float(prev_regular["low"].min()),
                    "close": prev_close,
                },
                "overnight": {"high": float(overnight["high"].max())},
                "ema_200": ema_200,
                "median_body_20": median_body_20,
            }
            ranked_candidates.append(
                {
                    "symbol": symbol,
                    "gap_pct": gap_pct,
                    "close_above_yesterday_high": float(bars["09:30"]["close"]) > float(prev_regular["high"].max()),
                }
            )

        ranked_candidates.sort(key=lambda item: item["gap_pct"], reverse=True)
        for rank, item in enumerate(ranked_candidates, start=1):
            item["rank"] = rank
        return ranked_candidates, candidate_context

    @staticmethod
    def _indicator_value(
        indicators: dict[str, Any],
        symbol: str,
        key: str,
        symbol_session: pl.DataFrame,
        target_timestamp,
    ) -> float | None:
        symbol_indicators = indicators.get(symbol, {})
        series = symbol_indicators.get(key)
        if series is None:
            return None
        timestamps = symbol_session["timestamp"].to_list()
        try:
            idx = timestamps.index(target_timestamp)
        except ValueError:
            return None
        if idx >= len(series):
            return None
        value = series[idx]
        return float(value) if value is not None else None

    @staticmethod
    def _median_body_before(symbol_session: pl.DataFrame, timestamp, lookback: int) -> float:
        timestamps = symbol_session["timestamp"].to_list()
        try:
            idx = timestamps.index(timestamp)
        except ValueError:
            return 0.0
        bodies = [
            abs(float(close) - float(open_))
            for open_, close in zip(symbol_session["open"].to_list(), symbol_session["close"].to_list(), strict=False)
        ]
        window = bodies[max(0, idx - lookback):idx]
        return float(median(window)) if window else 0.0

    @staticmethod
    def _body(bar: dict[str, Any]) -> float:
        return abs(float(bar["close"]) - float(bar["open"]))

    @staticmethod
    def _range(bar: dict[str, Any]) -> float:
        return max(float(bar["high"]) - float(bar["low"]), 0.0)

    def _activation_timestamp(self, reference_timestamp) -> Any:
        timestamp = reference_timestamp.replace(
            hour=_time_value(self.entry_time).hour,
            minute=_time_value(self.entry_time).minute,
        )
        return timestamp

    def _entry_occurs_after_evaluation(self) -> bool:
        return _time_value(self.entry_time) > _time_value(self.evaluation_time)

    @staticmethod
    def _gate(
        name: str,
        passed: bool,
        reason: str,
        value: float | None = None,
        threshold: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> CandidateGate:
        return CandidateGate(
            name=name,
            passed=passed,
            reason=reason,
            value=value,
            threshold=threshold,
            metadata=metadata or {},
        )
