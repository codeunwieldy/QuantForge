"""Vectorized backtesting engine using Polars columnar operations."""

import time
from datetime import date, datetime, time as clock_time
from typing import Any, Optional

import numpy as np
import polars as pl

from engine.data.universe import UniverseManager
from engine.models.borrow import BorrowCostModel
from engine.simulation.base import BacktestResult, BaseEngine
from engine.strategy.execution import ExecutionEngine
from engine.strategy.features import compute_all_indicators
from engine.strategy.ir import BaseStrategy, SignalFrame, StrategyData
from engine.strategy.risk import RiskManager
from engine.trace.decision_logger import DecisionLogger
from engine.trace.trace_schema import OrderDecision
from engine.trace.trace_writer import TraceWriter
from engine.types import (
    BacktestConfig, BarData, Fill, Order, OrderAction, OrderType,
    PortfolioState, Position, TradeRecord,
)


class VectorizedEngine(BaseEngine):
    """Vectorized backtesting engine using Polars for columnar operations.

    Flow:
    1. Load all OHLCV data into a Polars DataFrame
    2. Compute all indicators in bulk using Polars expressions
    3. Iterate over dates (not symbols) for portfolio-level decisions
    4. Apply signal logic, risk gates, and generate orders
    5. Apply transaction costs
    6. Compute portfolio time series
    7. Write traces per-row into Parquet
    """

    def __init__(
        self,
        config: BacktestConfig,
        strategy: BaseStrategy,
        backtest_id: str = "default",
    ):
        super().__init__(config, strategy, backtest_id)
        self.execution_engine = ExecutionEngine.from_config(config)
        self.risk_manager = RiskManager(config)
        self.decision_logger = DecisionLogger(backtest_id)
        self.borrow_model = BorrowCostModel(annualized_rate_bps=config.borrow_rate_bps)
        self.universe_manager = UniverseManager(symbols=config.symbols)

    def run(self, data: pl.DataFrame) -> BacktestResult:
        """Run the vectorized backtest."""
        start_time = time.time()

        # Validate and prepare data
        data = data.sort(["date", "symbol"])
        dates = sorted(data["date"].unique().to_list())
        symbols = data["symbol"].unique().to_list()

        if not dates:
            return BacktestResult(backtest_id=self.backtest_id, config=self.config)

        # Pre-compute indicators for all symbols
        all_indicators: dict[str, dict[str, Any]] = {}
        for symbol in symbols:
            all_indicators[symbol] = compute_all_indicators(data, symbol)

        # Initialize portfolio
        portfolio = PortfolioState(
            cash=self.config.initial_capital,
            equity=self.config.initial_capital,
        )

        # Track state
        equity_curve: list[dict[str, Any]] = []
        portfolio_series: list[dict[str, Any]] = []
        open_positions: dict[str, dict[str, Any]] = {}  # symbol -> entry info
        completed_trades: list[TradeRecord] = []
        peak_equity = self.config.initial_capital
        total_bars = len(dates)

        # Main simulation loop over dates
        for bar_idx, current_date in enumerate(dates):
            if self._cancelled:
                break

            # Get data for this date
            day_data = data.filter(pl.col("date") == current_date)
            universe = self.universe_manager.get_universe(current_date, data)

            # Update position mark-to-market
            for symbol, position in portfolio.positions.items():
                sym_row = day_data.filter(pl.col("symbol") == symbol)
                if not sym_row.is_empty():
                    current_price = sym_row["close"][0]
                    position.market_value = position.quantity * current_price
                    position.unrealized_pnl = (current_price - position.avg_entry_price) * position.quantity

            # Update equity
            portfolio.equity = portfolio.cash + sum(
                p.market_value for p in portfolio.positions.values()
            )
            peak_equity = max(peak_equity, portfolio.equity)

            # Apply borrow costs for short positions
            for symbol, position in portfolio.positions.items():
                if position.is_short:
                    cost = self.borrow_model.compute_daily_cost(symbol, abs(position.market_value))
                    portfolio.cash -= cost

            # Process each symbol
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

                # Begin trace logging
                self.decision_logger.begin_bar(bar)

                # Gate 1: Universe filter
                if not self.decision_logger.evaluate_universe_filter(symbol, universe):
                    order_decision = OrderDecision(action="block", blocked_by="universe_filter")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Gate 2: Data availability
                if not self.decision_logger.evaluate_data_availability(bar):
                    order_decision = OrderDecision(action="block", blocked_by="data_availability")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Gate 3: Warmup period
                if not self.decision_logger.evaluate_warmup(bar_idx, self.strategy.warmup_period):
                    order_decision = OrderDecision(action="block", blocked_by="warmup_period")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Get indicator values for this bar
                sym_indicators = all_indicators.get(symbol, {})
                indicator_snapshot = {}
                for ind_name, ind_series in sym_indicators.items():
                    if hasattr(ind_series, '__len__') and bar_idx < len(ind_series):
                        val = ind_series[bar_idx]
                        if val is not None:
                            indicator_snapshot[ind_name] = float(val)

                self.decision_logger.log_indicators(indicator_snapshot)

                # Gate 4: Signal evaluation
                strategy_data = StrategyData(
                    ohlcv=data.filter(pl.col("symbol") == symbol),
                    indicators=sym_indicators,
                    current_date=current_date,
                    current_bar_idx=bar_idx,
                    symbol=symbol,
                )
                signal_frame = self.strategy.generate_signals(strategy_data)
                signal_value = signal_frame.get(symbol, 0.0)
                self.decision_logger.evaluate_signal(signal_value)

                # Gate 5: Signal threshold
                has_position = not portfolio.get_position(symbol).is_flat
                if not self.decision_logger.evaluate_signal_threshold(
                    signal_value, self.strategy.entry_threshold, self.strategy.exit_threshold, has_position
                ):
                    order_decision = OrderDecision(action="hold")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Determine action
                position = portfolio.get_position(symbol)
                if signal_value > 0 and position.is_flat:
                    action = "buy"
                elif signal_value < 0 and position.is_long:
                    action = "sell"
                elif signal_value < 0 and position.is_flat and self.config.allow_short:
                    action = "sell"
                elif signal_value > 0 and position.is_short:
                    action = "buy"
                else:
                    order_decision = OrderDecision(action="hold")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Compute position size
                quantity = self.risk_manager.compute_position_size(
                    signal_strength=abs(signal_value),
                    price=bar.close,
                    portfolio=portfolio,
                    volatility=indicator_snapshot.get("volatility_21"),
                )

                if quantity <= 0:
                    order_decision = OrderDecision(action="hold")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                proposed_notional = quantity * bar.close

                # Gate 6: Position limit
                if not self.decision_logger.evaluate_position_limit(
                    proposed_notional / max(portfolio.total_value, 1),
                    self.config.max_position_pct,
                ):
                    order_decision = OrderDecision(action="block", blocked_by="position_limit")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Gate 7: Portfolio heat
                if not self.decision_logger.evaluate_portfolio_heat(
                    portfolio.invested_pct,
                    self.config.max_portfolio_heat,
                ):
                    order_decision = OrderDecision(action="block", blocked_by="portfolio_heat")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Gate 8: Drawdown gate
                current_dd = (peak_equity - portfolio.equity) / max(peak_equity, 1)
                if not self.decision_logger.evaluate_drawdown_gate(current_dd, self.config.drawdown_halt_threshold):
                    order_decision = OrderDecision(action="block", blocked_by="drawdown_gate")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Gate 9: Risk gate
                self.decision_logger.evaluate_risk_gate(True, "All risk checks passed")

                # Gate 10: Execution check
                if not self.decision_logger.evaluate_execution_check(
                    has_liquidity=bar.volume > 0,
                    volume=bar.volume,
                    order_size=quantity,
                ):
                    order_decision = OrderDecision(action="block", blocked_by="execution_check")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Gate 11: Submit order
                order_action = OrderAction.BUY if action == "buy" else OrderAction.SELL
                order = Order(
                    symbol=symbol,
                    action=order_action,
                    quantity=quantity,
                    order_type=OrderType.MARKET,
                    timestamp=bar.timestamp,
                )
                self.decision_logger.log_order_submitted(action, quantity, bar.close)

                # Execute order
                fill = self.execution_engine.execute_order(order, bar)

                if fill is None:
                    order_decision = OrderDecision(action="block", blocked_by="fill_failed")
                    self.decision_logger.finalize_bar(order_decision, portfolio)
                    continue

                # Gate 12: Fill result
                self.decision_logger.log_fill_result(
                    fill.fill_price, fill.quantity, fill.slippage, fill.commission
                )

                # Update portfolio
                self._apply_fill(fill, portfolio, open_positions, completed_trades, current_date)

                order_decision = OrderDecision(
                    action=action,
                    quantity=fill.quantity,
                    price=bar.close,
                    fill_price=fill.fill_price,
                    fill_quantity=fill.quantity,
                    slippage=fill.slippage,
                    commission=fill.commission,
                )
                self.decision_logger.finalize_bar(order_decision, portfolio)

            # Record equity curve
            portfolio.equity = portfolio.cash + sum(
                p.market_value for p in portfolio.positions.values()
            )
            equity_curve.append({
                "date": current_date,
                "equity": portfolio.equity,
                "cash": portfolio.cash,
                "invested": portfolio.equity - portfolio.cash,
            })

            portfolio_series.append({
                "date": current_date,
                **portfolio.to_dict(),
            })

            # Report progress
            if bar_idx % max(1, total_bars // 100) == 0:
                progress = (bar_idx + 1) / total_bars
                self.report_progress(progress, f"Processing {current_date}...")

        # Build result
        execution_time = time.time() - start_time
        traces_df = TraceWriter.traces_to_dataframe(self.decision_logger.get_traces())

        result = BacktestResult(
            backtest_id=self.backtest_id,
            config=self.config,
            equity_curve=equity_curve,
            trades=completed_trades,
            portfolio_series=portfolio_series,
            total_bars_processed=total_bars,
            execution_time_seconds=execution_time,
            traces_df=traces_df,
            portfolio_df=pl.DataFrame(portfolio_series) if portfolio_series else None,
            trades_df=None,
        )
        result.trades_df = result.to_trades_dataframe()

        self.report_progress(1.0, "Backtest complete")
        return result

    def _apply_fill(
        self,
        fill: Fill,
        portfolio: PortfolioState,
        open_positions: dict[str, dict[str, Any]],
        completed_trades: list[TradeRecord],
        current_date: date,
    ) -> None:
        """Apply a fill to the portfolio state."""
        position = portfolio.get_position(fill.symbol)
        portfolio.cash -= fill.commission

        if fill.action == OrderAction.BUY:
            if position.is_short:
                # Closing short position
                pnl = (position.avg_entry_price - fill.fill_price) * min(fill.quantity, abs(position.quantity))
                position.realized_pnl += pnl
                portfolio.cash += pnl + (fill.fill_price * min(fill.quantity, abs(position.quantity)))

                if fill.quantity >= abs(position.quantity):
                    # Fully closed
                    entry_info = open_positions.pop(fill.symbol, {})
                    completed_trades.append(TradeRecord(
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
                    position.quantity = fill.quantity - abs(position.quantity)
                    if position.quantity > 0:
                        position.avg_entry_price = fill.fill_price
                        open_positions[fill.symbol] = {"date": current_date, "price": fill.fill_price}
                    else:
                        position.quantity = 0
                        position.avg_entry_price = 0
                else:
                    position.quantity += fill.quantity
            else:
                # Opening or adding to long
                total_cost = position.quantity * position.avg_entry_price + fill.quantity * fill.fill_price
                position.quantity += fill.quantity
                position.avg_entry_price = total_cost / position.quantity if position.quantity > 0 else 0
                portfolio.cash -= fill.fill_price * fill.quantity

                if fill.symbol not in open_positions:
                    open_positions[fill.symbol] = {"date": current_date, "price": fill.fill_price}

        elif fill.action == OrderAction.SELL:
            if position.is_long:
                # Closing long position
                pnl = (fill.fill_price - position.avg_entry_price) * min(fill.quantity, position.quantity)
                position.realized_pnl += pnl
                portfolio.cash += fill.fill_price * min(fill.quantity, position.quantity)

                if fill.quantity >= position.quantity:
                    # Fully closed
                    entry_info = open_positions.pop(fill.symbol, {})
                    completed_trades.append(TradeRecord(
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
                    remaining = fill.quantity - position.quantity
                    if remaining > 0 and self.config.allow_short:
                        position.quantity = -remaining
                        position.avg_entry_price = fill.fill_price
                        open_positions[fill.symbol] = {"date": current_date, "price": fill.fill_price}
                    else:
                        position.quantity = 0
                        position.avg_entry_price = 0
                else:
                    position.quantity -= fill.quantity
            else:
                # Opening short
                if self.config.allow_short:
                    position.quantity -= fill.quantity
                    position.avg_entry_price = fill.fill_price
                    portfolio.cash += fill.fill_price * fill.quantity
                    if fill.symbol not in open_positions:
                        open_positions[fill.symbol] = {"date": current_date, "price": fill.fill_price}

        position.market_value = position.quantity * fill.fill_price
