"""Market replay backtesting engine with order book simulation."""

import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time as clock_time
from typing import Any, Optional

import numpy as np
import polars as pl

from engine.data.universe import UniverseManager
from engine.models.borrow import BorrowCostModel
from engine.simulation.base import BacktestResult, BaseEngine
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


@dataclass
class OrderBookLevel:
    """Simulated order book level."""
    price: float
    quantity: float
    n_orders: int = 1


@dataclass
class SimulatedOrderBook:
    """Simulated order book constructed from bar data."""
    bids: list[OrderBookLevel] = field(default_factory=list)
    asks: list[OrderBookLevel] = field(default_factory=list)
    mid_price: float = 0.0

    @classmethod
    def from_bar(cls, bar: BarData, n_levels: int = 10, spread_bps: float = 5.0) -> "SimulatedOrderBook":
        """Construct a simulated order book from bar OHLCV data."""
        mid = (bar.high + bar.low) / 2
        spread = mid * spread_bps / 10_000
        half_spread = spread / 2

        # Distribute volume across levels
        total_volume = max(bar.volume, 100)
        level_volume = total_volume / (2 * n_levels)

        bids = []
        asks = []

        for i in range(n_levels):
            bid_price = mid - half_spread - (i * spread * 0.5)
            ask_price = mid + half_spread + (i * spread * 0.5)

            # Volume decreases with distance from mid
            decay = np.exp(-0.3 * i)
            vol = max(1, int(level_volume * decay))

            bids.append(OrderBookLevel(price=round(bid_price, 4), quantity=vol))
            asks.append(OrderBookLevel(price=round(ask_price, 4), quantity=vol))

        return cls(bids=bids, asks=asks, mid_price=mid)

    def fill_buy_order(self, quantity: float) -> tuple[float, float]:
        """Simulate filling a buy order against the ask side.

        Returns (avg_fill_price, filled_quantity).
        """
        remaining = quantity
        total_cost = 0.0
        filled = 0.0

        for level in self.asks:
            if remaining <= 0:
                break
            fill_qty = min(remaining, level.quantity)
            total_cost += fill_qty * level.price
            filled += fill_qty
            remaining -= fill_qty

        if filled <= 0:
            return 0.0, 0.0

        avg_price = total_cost / filled
        return avg_price, filled

    def fill_sell_order(self, quantity: float) -> tuple[float, float]:
        """Simulate filling a sell order against the bid side.

        Returns (avg_fill_price, filled_quantity).
        """
        remaining = quantity
        total_proceeds = 0.0
        filled = 0.0

        for level in self.bids:
            if remaining <= 0:
                break
            fill_qty = min(remaining, level.quantity)
            total_proceeds += fill_qty * level.price
            filled += fill_qty
            remaining -= fill_qty

        if filled <= 0:
            return 0.0, 0.0

        avg_price = total_proceeds / filled
        return avg_price, filled


class MarketReplayEngine(BaseEngine):
    """Market replay engine that processes bars with order book simulation.

    Uses simulated order book to model fills based on:
    - Available liquidity at each price level
    - Time priority (FIFO)
    - Volume constraints
    """

    def __init__(
        self,
        config: BacktestConfig,
        strategy: BaseStrategy,
        backtest_id: str = "default",
        ob_levels: int = 10,
        ob_spread_bps: float = 5.0,
    ):
        super().__init__(config, strategy, backtest_id)
        self.ob_levels = ob_levels
        self.ob_spread_bps = ob_spread_bps
        self.execution_engine = ExecutionEngine.from_config(config)
        self.risk_manager = RiskManager(config)
        self.decision_logger = DecisionLogger(backtest_id)
        self.borrow_model = BorrowCostModel(annualized_rate_bps=config.borrow_rate_bps)
        self.universe_manager = UniverseManager(symbols=config.symbols)

    def run(self, data: pl.DataFrame) -> BacktestResult:
        """Run the market replay backtest."""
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
        all_indicators: dict[str, dict[str, Any]] = {}
        for symbol in symbols:
            all_indicators[symbol] = compute_all_indicators(data, symbol)

        # Initialize portfolio
        portfolio = PortfolioState(cash=self.config.initial_capital, equity=self.config.initial_capital)
        peak_equity = self.config.initial_capital
        open_positions: dict[str, dict[str, Any]] = {}
        completed_trades: list[TradeRecord] = []
        equity_curve: list[dict[str, Any]] = []
        portfolio_series: list[dict[str, Any]] = []
        pending_orders: list[Order] = []  # Orders waiting to be filled
        total_bars = len(dates)

        for bar_idx, current_date in enumerate(dates):
            if self._cancelled:
                break

            day_data = data.filter(pl.col("date") == current_date)
            universe = self.universe_manager.get_universe(current_date, data)

            # Step 1: Try to fill pending orders with simulated order book
            new_pending = []
            for order in pending_orders:
                sym_row = day_data.filter(pl.col("symbol") == order.symbol)
                if sym_row.is_empty():
                    new_pending.append(order)  # Keep pending
                    continue

                row = sym_row.row(0, named=True)
                timestamp = row.get("timestamp")
                if timestamp is None:
                    timestamp = datetime.combine(current_date, clock_time.min)
                bar = BarData(
                    timestamp=timestamp,
                    session_date=current_date,
                    symbol=order.symbol,
                    open=row["open"], high=row["high"],
                    low=row["low"], close=row["close"],
                    volume=int(row["volume"]),
                )

                # Simulate order book
                ob = SimulatedOrderBook.from_bar(bar, self.ob_levels, self.ob_spread_bps)

                if order.action == OrderAction.BUY:
                    fill_price, fill_qty = ob.fill_buy_order(order.quantity)
                else:
                    fill_price, fill_qty = ob.fill_sell_order(order.quantity)

                if fill_qty > 0:
                    commission = self.execution_engine.fee_model.compute_fee(fill_price, fill_qty)
                    slippage = abs(fill_price - bar.close)

                    fill = Fill(
                        symbol=order.symbol, action=order.action,
                        quantity=fill_qty, fill_price=fill_price,
                        slippage=slippage, commission=commission,
                        timestamp=timestamp,
                    )
                    self._apply_fill(fill, portfolio, open_positions, completed_trades, current_date)

                    # Partial fill: re-queue remainder
                    if fill_qty < order.quantity:
                        remaining_order = Order(
                            symbol=order.symbol, action=order.action,
                            quantity=order.quantity - fill_qty,
                            order_type=order.order_type,
                            limit_price=order.limit_price,
                        )
                        new_pending.append(remaining_order)
                else:
                    new_pending.append(order)

            pending_orders = new_pending

            # Step 2: Update mark-to-market
            for symbol, position in portfolio.positions.items():
                sym_row = day_data.filter(pl.col("symbol") == symbol)
                if not sym_row.is_empty():
                    price = sym_row["close"][0]
                    position.market_value = position.quantity * price
                    position.unrealized_pnl = (price - position.avg_entry_price) * position.quantity

            portfolio.equity = portfolio.cash + sum(p.market_value for p in portfolio.positions.values())
            peak_equity = max(peak_equity, portfolio.equity)

            # Apply borrow costs
            for symbol, position in portfolio.positions.items():
                if position.is_short:
                    cost = self.borrow_model.compute_daily_cost(symbol, abs(position.market_value))
                    portfolio.cash -= cost

            # Step 3: Generate new signals and orders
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
                    open=row["open"], high=row["high"],
                    low=row["low"], close=row["close"],
                    volume=int(row["volume"]),
                )

                self.decision_logger.begin_bar(bar)

                # Gate checks (same as vectorized but with order book fills)
                if not self.decision_logger.evaluate_universe_filter(symbol, universe):
                    self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="universe_filter"), portfolio)
                    continue

                if not self.decision_logger.evaluate_data_availability(bar):
                    self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="data_availability"), portfolio)
                    continue

                if not self.decision_logger.evaluate_warmup(bar_idx, self.strategy.warmup_period):
                    self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="warmup_period"), portfolio)
                    continue

                # Indicators
                sym_indicators = all_indicators.get(symbol, {})
                indicator_snapshot = {}
                for ind_name, ind_series in sym_indicators.items():
                    if hasattr(ind_series, '__len__') and bar_idx < len(ind_series):
                        val = ind_series[bar_idx]
                        if val is not None:
                            indicator_snapshot[ind_name] = float(val)
                self.decision_logger.log_indicators(indicator_snapshot)

                # Signal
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

                has_position = not portfolio.get_position(symbol).is_flat
                if not self.decision_logger.evaluate_signal_threshold(
                    signal_value, self.strategy.entry_threshold, self.strategy.exit_threshold, has_position
                ):
                    self.decision_logger.finalize_bar(OrderDecision(action="hold"), portfolio)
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
                    self.decision_logger.finalize_bar(OrderDecision(action="hold"), portfolio)
                    continue

                quantity = self.risk_manager.compute_position_size(
                    abs(signal_value), bar.close, portfolio
                )
                if quantity <= 0:
                    self.decision_logger.finalize_bar(OrderDecision(action="hold"), portfolio)
                    continue

                proposed_notional = quantity * bar.close
                total_value = max(portfolio.total_value, 1)

                if not self.decision_logger.evaluate_position_limit(proposed_notional / total_value, self.config.max_position_pct):
                    self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="position_limit"), portfolio)
                    continue

                if not self.decision_logger.evaluate_portfolio_heat(portfolio.invested_pct, self.config.max_portfolio_heat):
                    self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="portfolio_heat"), portfolio)
                    continue

                current_dd = (peak_equity - portfolio.equity) / max(peak_equity, 1)
                if not self.decision_logger.evaluate_drawdown_gate(current_dd, self.config.drawdown_halt_threshold):
                    self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="drawdown_gate"), portfolio)
                    continue

                self.decision_logger.evaluate_risk_gate(True, "Passed")
                if not self.decision_logger.evaluate_execution_check(bar.volume > 0, bar.volume, quantity):
                    self.decision_logger.finalize_bar(OrderDecision(action="block", blocked_by="execution_check"), portfolio)
                    continue

                order_action = OrderAction.BUY if action == "buy" else OrderAction.SELL
                self.decision_logger.log_order_submitted(action, quantity, bar.close)

                # Use order book for immediate fill attempt
                ob = SimulatedOrderBook.from_bar(bar, self.ob_levels, self.ob_spread_bps)
                if order_action == OrderAction.BUY:
                    fill_price, fill_qty = ob.fill_buy_order(quantity)
                else:
                    fill_price, fill_qty = ob.fill_sell_order(quantity)

                if fill_qty > 0:
                    commission = self.execution_engine.fee_model.compute_fee(fill_price, fill_qty)
                    slippage_amt = abs(fill_price - bar.close)

                    self.decision_logger.log_fill_result(fill_price, fill_qty, slippage_amt, commission)

                    fill = Fill(
                        symbol=symbol, action=order_action,
                        quantity=fill_qty, fill_price=fill_price,
                        slippage=slippage_amt, commission=commission,
                        timestamp=bar.timestamp,
                    )
                    self._apply_fill(fill, portfolio, open_positions, completed_trades, current_date)

                    # Queue remainder
                    if fill_qty < quantity:
                        pending_orders.append(Order(
                            symbol=symbol, action=order_action,
                            quantity=quantity - fill_qty, order_type=OrderType.MARKET, timestamp=bar.timestamp,
                        ))

                    order_decision = OrderDecision(
                        action=action, quantity=fill_qty, price=bar.close,
                        fill_price=fill_price, fill_quantity=fill_qty,
                        slippage=slippage_amt, commission=commission,
                    )
                else:
                    pending_orders.append(Order(
                        symbol=symbol, action=order_action,
                        quantity=quantity, order_type=OrderType.MARKET, timestamp=bar.timestamp,
                    ))
                    order_decision = OrderDecision(action="block", blocked_by="no_liquidity")

                self.decision_logger.finalize_bar(order_decision, portfolio)

            # Record
            portfolio.equity = portfolio.cash + sum(p.market_value for p in portfolio.positions.values())
            equity_curve.append({
                "date": current_date,
                "equity": portfolio.equity,
                "cash": portfolio.cash,
                "invested": portfolio.equity - portfolio.cash,
            })
            portfolio_series.append({"date": current_date, **portfolio.to_dict()})

            if bar_idx % max(1, total_bars // 100) == 0:
                self.report_progress((bar_idx + 1) / total_bars, f"Processing {current_date}...")

        execution_time = time.time() - start_time
        traces_df = TraceWriter.traces_to_dataframe(self.decision_logger.get_traces())

        result = BacktestResult(
            backtest_id=self.backtest_id, config=self.config,
            equity_curve=equity_curve, trades=completed_trades,
            portfolio_series=portfolio_series, total_bars_processed=total_bars,
            execution_time_seconds=execution_time, traces_df=traces_df,
            portfolio_df=pl.DataFrame(portfolio_series) if portfolio_series else None,
        )
        result.trades_df = result.to_trades_dataframe()
        self.report_progress(1.0, "Backtest complete")
        return result

    def _apply_fill(
        self, fill: Fill, portfolio: PortfolioState,
        open_positions: dict[str, dict[str, Any]],
        completed_trades: list[TradeRecord], current_date: date,
    ) -> None:
        """Apply fill to portfolio (shared logic)."""
        position = portfolio.get_position(fill.symbol)
        portfolio.cash -= fill.commission

        if fill.action == OrderAction.BUY:
            if position.is_short:
                pnl = (position.avg_entry_price - fill.fill_price) * min(fill.quantity, abs(position.quantity))
                position.realized_pnl += pnl
                portfolio.cash += pnl + (fill.fill_price * min(fill.quantity, abs(position.quantity)))
                if fill.quantity >= abs(position.quantity):
                    entry_info = open_positions.pop(fill.symbol, {})
                    completed_trades.append(TradeRecord(
                        symbol=fill.symbol, entry_date=entry_info.get("date", current_date),
                        exit_date=current_date, action="short",
                        quantity=abs(position.quantity), entry_price=position.avg_entry_price,
                        exit_price=fill.fill_price,
                        pnl=pnl - fill.commission, pnl_pct=pnl / max(abs(position.notional), 1),
                        hold_period=(current_date - entry_info.get("date", current_date)).days,
                        slippage=fill.slippage, commission=fill.commission,
                    ))
                    position.quantity = 0
                    position.avg_entry_price = 0
                else:
                    position.quantity += fill.quantity
            else:
                total_cost = position.quantity * position.avg_entry_price + fill.quantity * fill.fill_price
                position.quantity += fill.quantity
                position.avg_entry_price = total_cost / position.quantity if position.quantity > 0 else 0
                portfolio.cash -= fill.fill_price * fill.quantity
                if fill.symbol not in open_positions:
                    open_positions[fill.symbol] = {"date": current_date, "price": fill.fill_price}
        elif fill.action == OrderAction.SELL:
            if position.is_long:
                pnl = (fill.fill_price - position.avg_entry_price) * min(fill.quantity, position.quantity)
                position.realized_pnl += pnl
                portfolio.cash += fill.fill_price * min(fill.quantity, position.quantity)
                if fill.quantity >= position.quantity:
                    entry_info = open_positions.pop(fill.symbol, {})
                    completed_trades.append(TradeRecord(
                        symbol=fill.symbol, entry_date=entry_info.get("date", current_date),
                        exit_date=current_date, action="long",
                        quantity=position.quantity, entry_price=position.avg_entry_price,
                        exit_price=fill.fill_price,
                        pnl=pnl - fill.commission, pnl_pct=pnl / max(position.notional, 1),
                        hold_period=(current_date - entry_info.get("date", current_date)).days,
                        slippage=fill.slippage, commission=fill.commission,
                    ))
                    position.quantity = 0
                    position.avg_entry_price = 0
                else:
                    position.quantity -= fill.quantity
            elif self.config.allow_short:
                position.quantity -= fill.quantity
                position.avg_entry_price = fill.fill_price
                portfolio.cash += fill.fill_price * fill.quantity
                if fill.symbol not in open_positions:
                    open_positions[fill.symbol] = {"date": current_date, "price": fill.fill_price}

        position.market_value = position.quantity * fill.fill_price
