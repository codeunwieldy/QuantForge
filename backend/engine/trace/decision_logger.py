"""Decision logger that captures every gate evaluation per bar."""

import time
from typing import Any, Optional

from engine.trace.trace_schema import DecisionTrace, GateResult, OrderDecision
from engine.types import BacktestConfig, BarData, OrderAction, PortfolioState


class DecisionLogger:
    """Logs every decision gate evaluated during a backtest.

    This logger captures the full trace of why the strategy did or did not
    trade on each bar, including all gate evaluations, indicator values,
    and the final order decision.
    """

    def __init__(self, backtest_id: str):
        self.backtest_id = backtest_id
        self.traces: list[DecisionTrace] = []
        self._current_gates: list[GateResult] = []
        self._current_bar: Optional[BarData] = None
        self._current_indicators: dict[str, float] = {}
        self._blocked: bool = False
        self._blocked_by: Optional[str] = None

    def begin_bar(self, bar: BarData) -> None:
        """Start logging for a new bar/symbol."""
        self._current_bar = bar
        self._current_gates = []
        self._current_indicators = {}
        self._blocked = False
        self._blocked_by = None

    def log_gate(
        self,
        gate_name: str,
        passed: bool,
        reason: str,
        value: Optional[float] = None,
        threshold: Optional[float] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Log a gate evaluation. Returns whether the gate passed.

        If a previous gate has already blocked, this gate is marked as skipped
        but still recorded.
        """
        if self._blocked:
            gate = GateResult(
                gate_name=gate_name,
                passed=False,
                reason=f"Skipped (blocked by {self._blocked_by})",
                value=value,
                threshold=threshold,
                metadata=metadata or {},
            )
        else:
            gate = GateResult(
                gate_name=gate_name,
                passed=passed,
                reason=reason,
                value=value,
                threshold=threshold,
                metadata=metadata or {},
            )
            if not passed:
                self._blocked = True
                self._blocked_by = gate_name

        self._current_gates.append(gate)
        return gate.passed

    def log_indicators(self, indicators: dict[str, float]) -> None:
        """Log current indicator values."""
        self._current_indicators.update(indicators)

    def finalize_bar(
        self,
        order: OrderDecision,
        portfolio_state: PortfolioState,
        trace_type: str = "decision",
        metadata: Optional[dict[str, Any]] = None,
    ) -> DecisionTrace:
        """Finalize and store the trace for the current bar."""
        if self._current_bar is None:
            raise RuntimeError("Must call begin_bar before finalize_bar")

        trace = DecisionTrace(
            backtest_id=self.backtest_id,
            date=self._current_bar.date,
            timestamp=self._current_bar.timestamp,
            symbol=self._current_bar.symbol,
            bar_open=self._current_bar.open,
            bar_high=self._current_bar.high,
            bar_low=self._current_bar.low,
            bar_close=self._current_bar.close,
            bar_volume=self._current_bar.volume,
            gates=self._current_gates.copy(),
            order=order,
            portfolio_state=portfolio_state.to_dict(),
            indicators=self._current_indicators.copy(),
            timestamp_ns=time.time_ns(),
            trace_type=trace_type,
            metadata=metadata or {},
        )
        self.traces.append(trace)
        self._current_bar = None
        return trace

    def evaluate_universe_filter(self, symbol: str, universe: set[str]) -> bool:
        """Gate 1: Check if symbol is in the universe."""
        in_universe = symbol in universe
        return self.log_gate(
            "universe_filter",
            passed=in_universe,
            reason=f"Symbol {symbol} {'is' if in_universe else 'is not'} in universe",
        )

    def evaluate_data_availability(self, bar: BarData) -> bool:
        """Gate 2: Check if OHLCV data is complete."""
        has_data = all([
            bar.open > 0,
            bar.high > 0,
            bar.low > 0,
            bar.close > 0,
            bar.volume >= 0,
        ])
        return self.log_gate(
            "data_availability",
            passed=has_data,
            reason="Data complete" if has_data else "Missing or invalid OHLCV data",
        )

    def evaluate_warmup(self, current_bar_idx: int, required_bars: int) -> bool:
        """Gate 3: Check warmup period."""
        passed = current_bar_idx >= required_bars
        return self.log_gate(
            "warmup_period",
            passed=passed,
            reason=f"Bar {current_bar_idx}/{required_bars} {'sufficient' if passed else 'insufficient'}",
            value=float(current_bar_idx),
            threshold=float(required_bars),
        )

    def evaluate_signal(self, signal_value: float) -> float:
        """Gate 4: Log signal evaluation (always passes, just records value)."""
        self.log_gate(
            "signal_evaluation",
            passed=True,
            reason=f"Signal evaluated: {signal_value:.6f}",
            value=signal_value,
        )
        return signal_value

    def evaluate_signal_threshold(
        self, signal_value: float, entry_threshold: float, exit_threshold: float, has_position: bool
    ) -> bool:
        """Gate 5: Check if signal exceeds entry/exit threshold."""
        if has_position:
            passed = abs(signal_value) >= exit_threshold
            threshold = exit_threshold
            reason_type = "exit"
        else:
            passed = abs(signal_value) >= entry_threshold
            threshold = entry_threshold
            reason_type = "entry"

        return self.log_gate(
            "signal_threshold",
            passed=passed,
            reason=f"Signal {signal_value:.4f} {'exceeds' if passed else 'below'} {reason_type} threshold {threshold:.4f}",
            value=signal_value,
            threshold=threshold,
        )

    def evaluate_position_limit(
        self, proposed_pct: float, max_pct: float
    ) -> bool:
        """Gate 6: Check position size limit."""
        passed = proposed_pct <= max_pct
        return self.log_gate(
            "position_limit",
            passed=passed,
            reason=f"Position {proposed_pct:.2%} {'within' if passed else 'exceeds'} limit {max_pct:.2%}",
            value=proposed_pct,
            threshold=max_pct,
        )

    def evaluate_portfolio_heat(
        self, current_heat: float, max_heat: float
    ) -> bool:
        """Gate 7: Check portfolio heat (total invested %)."""
        passed = current_heat <= max_heat
        return self.log_gate(
            "portfolio_heat",
            passed=passed,
            reason=f"Portfolio heat {current_heat:.2%} {'within' if passed else 'exceeds'} limit {max_heat:.2%}",
            value=current_heat,
            threshold=max_heat,
        )

    def evaluate_drawdown_gate(
        self, current_drawdown: float, halt_threshold: float
    ) -> bool:
        """Gate 8: Check drawdown halt."""
        passed = abs(current_drawdown) < halt_threshold
        return self.log_gate(
            "drawdown_gate",
            passed=passed,
            reason=f"Drawdown {current_drawdown:.2%} {'below' if passed else 'exceeds'} halt {halt_threshold:.2%}",
            value=current_drawdown,
            threshold=halt_threshold,
        )

    def evaluate_risk_gate(self, passed: bool, reason: str) -> bool:
        """Gate 9: Custom risk rules."""
        return self.log_gate("risk_gate", passed=passed, reason=reason)

    def evaluate_execution_check(
        self, has_liquidity: bool, volume: int, order_size: float
    ) -> bool:
        """Gate 10: Check execution feasibility."""
        participation = order_size / max(volume, 1)
        passed = has_liquidity and participation < 0.1  # max 10% of volume
        return self.log_gate(
            "execution_check",
            passed=passed,
            reason=f"{'Sufficient' if passed else 'Insufficient'} liquidity (participation: {participation:.2%})",
            value=participation,
            threshold=0.1,
        )

    def log_order_submitted(self, action: str, quantity: float, price: float) -> None:
        """Gate 11: Log order submission."""
        self.log_gate(
            "order_submitted",
            passed=True,
            reason=f"{action} {quantity:.2f} @ {price:.4f}",
            value=quantity,
        )

    def log_fill_result(
        self, fill_price: float, fill_quantity: float, slippage: float, commission: float
    ) -> None:
        """Gate 12: Log fill result."""
        self.log_gate(
            "fill_result",
            passed=True,
            reason=f"Filled {fill_quantity:.2f} @ {fill_price:.4f} (slip={slippage:.4f}, comm={commission:.4f})",
            value=fill_price,
            metadata={"slippage": slippage, "commission": commission},
        )

    def get_traces(self) -> list[DecisionTrace]:
        """Return all collected traces."""
        return self.traces

    def clear(self) -> None:
        """Clear all traces."""
        self.traces.clear()
