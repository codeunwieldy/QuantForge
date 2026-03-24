"""Event-driven backtesting engine with standard event loop."""

import time
from datetime import date, datetime, time as clock_time
from typing import Any, Optional

import polars as pl

from engine.data.universe import UniverseManager
from engine.models.borrow import BorrowCostModel
from engine.simulation.base import BacktestResult, BaseEngine
from engine.simulation.event_queue import EventQueue
from engine.simulation.events import EventType, FillEvent, MarketEvent, OrderEvent, SignalEvent
from engine.simulation.trade_plan_runtime import TradePlanRuntime
from engine.strategy.execution import ExecutionEngine
from engine.strategy.features import compute_all_indicators
from engine.strategy.ir import BaseStrategy, StrategyData
from engine.strategy.risk import RiskManager
from engine.trace.decision_logger import DecisionLogger
from engine.trace.trace_schema import OrderDecision
from engine.trace.trace_writer import TraceWriter
from engine.types import (
    BacktestConfig, BarData, Fill, Order, OrderAction, OrderType,
    PortfolioState, Position, TradeRecord,
)


class EventDrivenEngine(BaseEngine):
    """Event-driven backtesting engine.

    Standard event loop with 4 event types:
    - MarketEvent: new bar data
    - SignalEvent: strategy generated signal
    - OrderEvent: order placed
    - FillEvent: order filled

    Flow per bar:
    1. Emit MarketEvent
    2. Strategy handler -> emit SignalEvent if applicable
    3. Portfolio handler -> emit OrderEvent
    4. Broker handler -> simulate fill -> emit FillEvent
    5. Update portfolio state
    6. Log DecisionTrace
    """

    def __init__(
        self,
        config: BacktestConfig,
        strategy: BaseStrategy,
        backtest_id: str = "default",
    ):
        super().__init__(config, strategy, backtest_id)
        self.event_queue = EventQueue()
        self.execution_engine = ExecutionEngine.from_config(config)
        self.risk_manager = RiskManager(config)
        self.decision_logger = DecisionLogger(backtest_id)
        self.borrow_model = BorrowCostModel(annualized_rate_bps=config.borrow_rate_bps)
        self.universe_manager = UniverseManager(symbols=config.symbols)

        # State
        self._portfolio = PortfolioState(
            cash=config.initial_capital,
            equity=config.initial_capital,
        )
        self._peak_equity = config.initial_capital
        self._current_bars: dict[str, BarData] = {}
        self._all_indicators: dict[str, dict[str, Any]] = {}
        self._open_positions: dict[str, dict[str, Any]] = {}
        self._completed_trades: list[TradeRecord] = []
        self._equity_curve: list[dict[str, Any]] = []
        self._portfolio_series: list[dict[str, Any]] = []
        self._bar_idx: int = 0

    def run(self, data: pl.DataFrame) -> BacktestResult:
        """Run the event-driven backtest."""
        if self.config.is_intraday and type(self.strategy).generate_trade_plans is not BaseStrategy.generate_trade_plans:
            runtime = TradePlanRuntime(
                config=self.config,
                strategy=self.strategy,
                backtest_id=self.backtest_id,
                execution_engine=self.execution_engine,
                report_progress=self.report_progress,
                cancelled=lambda: self._cancelled,
            )
            return runtime.run(data)

        start_time = time.time()

        data = data.sort(["date", "symbol"])
        dates = sorted(data["date"].unique().to_list())
        symbols = data["symbol"].unique().to_list()

        if not dates:
            return BacktestResult(backtest_id=self.backtest_id, config=self.config)

        # Pre-compute indicators
        for symbol in symbols:
            self._all_indicators[symbol] = compute_all_indicators(data, symbol)

        total_bars = len(dates)

        # Main loop: iterate over dates and process events
        for self._bar_idx, current_date in enumerate(dates):
            if self._cancelled:
                break

            day_data = data.filter(pl.col("date") == current_date)

            # Emit MarketEvent for each symbol
            for symbol in symbols:
                sym_row = day_data.filter(pl.col("symbol") == symbol)
                if sym_row.is_empty():
                    continue

                row = sym_row.row(0, named=True)
                timestamp = row.get("timestamp")
                if timestamp is None:
                    timestamp = datetime.combine(current_date, clock_time.min)
                bar = BarData(
                    timestamp=timestamp,
                    session_date=current_date,
                    symbol=symbol,
                    open=row["open"],
                    high=row["high"],
                    low=row["low"],
                    close=row["close"],
                    volume=int(row["volume"]),
                )
                self._current_bars[symbol] = bar
                self.event_queue.push(MarketEvent(timestamp=timestamp, bar=bar))

            # Process all events for this timestamp
            while not self.event_queue.is_empty:
                event = self.event_queue.pop()

                if event.event_type == EventType.MARKET:
                    self._handle_market_event(event, data)
                elif event.event_type == EventType.SIGNAL:
                    self._handle_signal_event(event)
                elif event.event_type == EventType.ORDER:
                    self._handle_order_event(event)
                elif event.event_type == EventType.FILL:
                    self._handle_fill_event(event, current_date)

            # End-of-day: update portfolio mark-to-market
            for symbol, position in self._portfolio.positions.items():
                if symbol in self._current_bars:
                    bar = self._current_bars[symbol]
                    position.market_value = position.quantity * bar.close
                    position.unrealized_pnl = (bar.close - position.avg_entry_price) * position.quantity

            # Apply borrow costs
            for symbol, position in self._portfolio.positions.items():
                if position.is_short:
                    cost = self.borrow_model.compute_daily_cost(symbol, abs(position.market_value))
                    self._portfolio.cash -= cost

            self._portfolio.equity = self._portfolio.cash + sum(
                p.market_value for p in self._portfolio.positions.values()
            )
            self._peak_equity = max(self._peak_equity, self._portfolio.equity)

            self._equity_curve.append({
                "date": current_date,
                "equity": self._portfolio.equity,
                "cash": self._portfolio.cash,
                "invested": self._portfolio.equity - self._portfolio.cash,
            })

            self._portfolio_series.append({
                "date": current_date,
                **self._portfolio.to_dict(),
            })

            # Progress
            if self._bar_idx % max(1, total_bars // 100) == 0:
                self.report_progress((self._bar_idx + 1) / total_bars, f"Processing {current_date}...")

        execution_time = time.time() - start_time
        traces_df = TraceWriter.traces_to_dataframe(self.decision_logger.get_traces())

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
        result.trades_df = result.to_trades_dataframe()
        self.report_progress(1.0, "Backtest complete")
        return result

    def _handle_market_event(self, event: MarketEvent, full_data: pl.DataFrame) -> None:
        """Handle a MarketEvent: evaluate strategy and emit signals."""
        bar = event.bar
        if bar is None:
            return

        symbol = bar.symbol
        universe = self.universe_manager.get_universe(bar.date, full_data)

        self.decision_logger.begin_bar(bar)

        # Gates 1-3
        if not self.decision_logger.evaluate_universe_filter(symbol, universe):
            self.decision_logger.finalize_bar(
                OrderDecision(action="block", blocked_by="universe_filter"),
                self._portfolio,
            )
            return

        if not self.decision_logger.evaluate_data_availability(bar):
            self.decision_logger.finalize_bar(
                OrderDecision(action="block", blocked_by="data_availability"),
                self._portfolio,
            )
            return

        if not self.decision_logger.evaluate_warmup(self._bar_idx, self.strategy.warmup_period):
            self.decision_logger.finalize_bar(
                OrderDecision(action="block", blocked_by="warmup_period"),
                self._portfolio,
            )
            return

        # Compute indicators snapshot
        sym_indicators = self._all_indicators.get(symbol, {})
        indicator_snapshot = {}
        for ind_name, ind_series in sym_indicators.items():
            if hasattr(ind_series, '__len__') and self._bar_idx < len(ind_series):
                val = ind_series[self._bar_idx]
                if val is not None:
                    indicator_snapshot[ind_name] = float(val)
        self.decision_logger.log_indicators(indicator_snapshot)

        # Generate signal
        strategy_data = StrategyData(
            ohlcv=full_data.filter(pl.col("symbol") == symbol),
            indicators=sym_indicators,
            current_date=bar.date,
            current_bar_idx=self._bar_idx,
            symbol=symbol,
        )
        signal_frame = self.strategy.generate_signals(strategy_data)
        signal_value = signal_frame.get(symbol, 0.0)
        self.decision_logger.evaluate_signal(signal_value)

        # Gate 5: Threshold check
        has_position = not self._portfolio.get_position(symbol).is_flat
        if not self.decision_logger.evaluate_signal_threshold(
            signal_value, self.strategy.entry_threshold, self.strategy.exit_threshold, has_position
        ):
            self.decision_logger.finalize_bar(OrderDecision(action="hold"), self._portfolio)
            return

        # Emit signal event
        self.event_queue.push(SignalEvent(
            timestamp=bar.date,
            symbol=symbol,
            signal_value=signal_value,
        ))

    def _handle_signal_event(self, event: SignalEvent) -> None:
        """Handle a SignalEvent: generate orders based on signal."""
        symbol = event.symbol
        signal_value = event.signal_value
        bar = self._current_bars.get(symbol)
        if bar is None:
            return

        position = self._portfolio.get_position(symbol)

        # Determine action
        if signal_value > 0 and position.is_flat:
            action = "buy"
        elif signal_value < 0 and position.is_long:
            action = "sell"
        elif signal_value < 0 and position.is_flat and self.config.allow_short:
            action = "sell"
        elif signal_value > 0 and position.is_short:
            action = "buy"
        else:
            self.decision_logger.finalize_bar(OrderDecision(action="hold"), self._portfolio)
            return

        # Position sizing
        quantity = self.risk_manager.compute_position_size(
            signal_strength=abs(signal_value),
            price=bar.close,
            portfolio=self._portfolio,
        )

        if quantity <= 0:
            self.decision_logger.finalize_bar(OrderDecision(action="hold"), self._portfolio)
            return

        # Risk gates 6-10
        proposed_notional = quantity * bar.close
        total_value = max(self._portfolio.total_value, 1)

        if not self.decision_logger.evaluate_position_limit(proposed_notional / total_value, self.config.max_position_pct):
            self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="position_limit"), self._portfolio)
            return

        if not self.decision_logger.evaluate_portfolio_heat(self._portfolio.invested_pct, self.config.max_portfolio_heat):
            self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="portfolio_heat"), self._portfolio)
            return

        current_dd = (self._peak_equity - self._portfolio.equity) / max(self._peak_equity, 1)
        if not self.decision_logger.evaluate_drawdown_gate(current_dd, self.config.drawdown_halt_threshold):
            self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="drawdown_gate"), self._portfolio)
            return

        self.decision_logger.evaluate_risk_gate(True, "All risk checks passed")

        if not self.decision_logger.evaluate_execution_check(bar.volume > 0, bar.volume, quantity):
            self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="execution_check"), self._portfolio)
            return

        # Emit order
        order_action = OrderAction.BUY if action == "buy" else OrderAction.SELL
        order = Order(symbol=symbol, action=order_action, quantity=quantity, order_type=OrderType.MARKET, timestamp=bar.timestamp)
        self.decision_logger.log_order_submitted(action, quantity, bar.close)

        self.event_queue.push(OrderEvent(timestamp=bar.timestamp, order=order))

    def _handle_order_event(self, event: OrderEvent) -> None:
        """Handle an OrderEvent: execute the order."""
        order = event.order
        if order is None:
            return

        bar = self._current_bars.get(order.symbol)
        if bar is None:
            return

        fill = self.execution_engine.execute_order(order, bar)
        if fill is None:
            self.decision_logger.finalize_bar(
                OrderDecision(action="block", blocked_by="fill_failed"),
                self._portfolio,
            )
            return

        self.decision_logger.log_fill_result(fill.fill_price, fill.quantity, fill.slippage, fill.commission)
        self.event_queue.push(FillEvent(timestamp=event.timestamp, fill=fill))

    def _handle_fill_event(self, event: FillEvent, current_date: date) -> None:
        """Handle a FillEvent: update portfolio."""
        fill = event.fill
        if fill is None:
            return

        action = "buy" if fill.action == OrderAction.BUY else "sell"
        bar = self._current_bars.get(fill.symbol)

        # Apply fill to portfolio (same logic as vectorized engine)
        position = self._portfolio.get_position(fill.symbol)
        self._portfolio.cash -= fill.commission

        if fill.action == OrderAction.BUY:
            if position.is_short:
                pnl = (position.avg_entry_price - fill.fill_price) * min(fill.quantity, abs(position.quantity))
                position.realized_pnl += pnl
                self._portfolio.cash += pnl + (fill.fill_price * min(fill.quantity, abs(position.quantity)))

                if fill.quantity >= abs(position.quantity):
                    entry_info = self._open_positions.pop(fill.symbol, {})
                    self._completed_trades.append(TradeRecord(
                        symbol=fill.symbol,
                        entry_date=entry_info.get("date", current_date),
                        exit_date=current_date,
                        action="short",
                        quantity=abs(position.quantity),
                        entry_price=position.avg_entry_price,
                        exit_price=fill.fill_price,
                        pnl=pnl - fill.commission,
                        pnl_pct=pnl / max(abs(position.notional), 1),
                        hold_period=(current_date - entry_info.get("date", current_date)).days,
                        slippage=fill.slippage,
                        commission=fill.commission,
                    ))
                    position.quantity = 0
                    position.avg_entry_price = 0
                else:
                    position.quantity += fill.quantity
            else:
                total_cost = position.quantity * position.avg_entry_price + fill.quantity * fill.fill_price
                position.quantity += fill.quantity
                position.avg_entry_price = total_cost / position.quantity if position.quantity > 0 else 0
                self._portfolio.cash -= fill.fill_price * fill.quantity
                if fill.symbol not in self._open_positions:
                    self._open_positions[fill.symbol] = {"date": current_date, "price": fill.fill_price}

        elif fill.action == OrderAction.SELL:
            if position.is_long:
                pnl = (fill.fill_price - position.avg_entry_price) * min(fill.quantity, position.quantity)
                position.realized_pnl += pnl
                self._portfolio.cash += fill.fill_price * min(fill.quantity, position.quantity)

                if fill.quantity >= position.quantity:
                    entry_info = self._open_positions.pop(fill.symbol, {})
                    self._completed_trades.append(TradeRecord(
                        symbol=fill.symbol,
                        entry_date=entry_info.get("date", current_date),
                        exit_date=current_date,
                        action="long",
                        quantity=position.quantity,
                        entry_price=position.avg_entry_price,
                        exit_price=fill.fill_price,
                        pnl=pnl - fill.commission,
                        pnl_pct=pnl / max(position.notional, 1),
                        hold_period=(current_date - entry_info.get("date", current_date)).days,
                        slippage=fill.slippage,
                        commission=fill.commission,
                    ))
                    position.quantity = 0
                    position.avg_entry_price = 0
                else:
                    position.quantity -= fill.quantity
            elif self.config.allow_short:
                position.quantity -= fill.quantity
                position.avg_entry_price = fill.fill_price
                self._portfolio.cash += fill.fill_price * fill.quantity
                if fill.symbol not in self._open_positions:
                    self._open_positions[fill.symbol] = {"date": current_date, "price": fill.fill_price}

        position.market_value = position.quantity * fill.fill_price

        order_decision = OrderDecision(
            action=action,
            quantity=fill.quantity,
            price=bar.close if bar else fill.fill_price,
            fill_price=fill.fill_price,
            fill_quantity=fill.quantity,
            slippage=fill.slippage,
            commission=fill.commission,
        )
        self.decision_logger.finalize_bar(order_decision, self._portfolio)
