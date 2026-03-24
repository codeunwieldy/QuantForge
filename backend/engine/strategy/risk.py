"""Risk management utilities."""

from typing import Any, Optional

import numpy as np

from engine.types import BacktestConfig, PortfolioState, Position


class RiskManager:
    """Evaluates risk constraints for order generation."""

    def __init__(self, config: BacktestConfig):
        self.config = config
        self._peak_equity: float = config.initial_capital
        self._daily_pnl: list[float] = []
        self._max_daily_loss: float = 0.0

    def update(self, equity: float, daily_pnl: float) -> None:
        """Update risk state with new equity and PnL."""
        self._peak_equity = max(self._peak_equity, equity)
        self._daily_pnl.append(daily_pnl)
        self._max_daily_loss = min(self._max_daily_loss, daily_pnl)

    @property
    def current_drawdown(self) -> float:
        """Current drawdown from peak as a positive fraction."""
        if self._peak_equity <= 0:
            return 0.0
        equity = self._peak_equity + sum(self._daily_pnl[-1:])
        return max(0, (self._peak_equity - equity) / self._peak_equity)

    @property
    def peak_equity(self) -> float:
        return self._peak_equity

    def check_drawdown_halt(self, current_equity: float) -> tuple[bool, str]:
        """Check if drawdown exceeds halt threshold.

        Returns (passed, reason).
        """
        if self._peak_equity <= 0:
            return True, "No peak equity established"

        drawdown = (self._peak_equity - current_equity) / self._peak_equity
        passed = drawdown < self.config.drawdown_halt_threshold
        reason = (
            f"Drawdown {drawdown:.2%} {'below' if passed else 'exceeds'} "
            f"halt threshold {self.config.drawdown_halt_threshold:.2%}"
        )
        return passed, reason

    def check_position_size(
        self,
        symbol: str,
        proposed_notional: float,
        portfolio: PortfolioState,
    ) -> tuple[bool, str, float]:
        """Check if proposed position size is within limits.

        Returns (passed, reason, position_pct).
        """
        total = portfolio.total_value
        if total <= 0:
            return False, "Portfolio value is zero or negative", 0.0

        position_pct = abs(proposed_notional) / total
        passed = position_pct <= self.config.max_position_pct
        reason = (
            f"Position {position_pct:.2%} {'within' if passed else 'exceeds'} "
            f"limit {self.config.max_position_pct:.2%}"
        )
        return passed, reason, position_pct

    def check_portfolio_heat(self, portfolio: PortfolioState) -> tuple[bool, str, float]:
        """Check total portfolio exposure.

        Returns (passed, reason, current_heat).
        """
        heat = portfolio.invested_pct
        passed = heat <= self.config.max_portfolio_heat
        reason = (
            f"Portfolio heat {heat:.2%} {'within' if passed else 'exceeds'} "
            f"limit {self.config.max_portfolio_heat:.2%}"
        )
        return passed, reason, heat

    def check_sector_concentration(
        self,
        symbol: str,
        sector: Optional[str],
        sector_weights: dict[str, float],
    ) -> tuple[bool, str]:
        """Check sector concentration limit.

        Returns (passed, reason).
        """
        if sector is None:
            return True, "No sector classification"

        current = sector_weights.get(sector, 0.0)
        passed = current <= self.config.max_sector_concentration
        reason = (
            f"Sector '{sector}' weight {current:.2%} "
            f"{'within' if passed else 'exceeds'} limit {self.config.max_sector_concentration:.2%}"
        )
        return passed, reason

    def check_short_allowed(self, action: str) -> tuple[bool, str]:
        """Check if short selling is allowed.

        Returns (passed, reason).
        """
        if action == "sell" and not self.config.allow_short:
            return False, "Short selling is not allowed"
        return True, "Short selling check passed"

    def compute_position_size(
        self,
        signal_strength: float,
        price: float,
        portfolio: PortfolioState,
        volatility: Optional[float] = None,
    ) -> float:
        """Compute position size based on signal strength and risk budget.

        Uses volatility targeting if available.
        """
        total = portfolio.total_value
        base_weight = self.config.max_position_pct * abs(signal_strength)

        if volatility is not None and volatility > 0:
            # Target 15% annualized portfolio vol contribution per position
            target_vol = 0.15
            vol_scaled_weight = target_vol / (volatility * np.sqrt(252))
            base_weight = min(base_weight, vol_scaled_weight)

        # Cap at max position size
        weight = min(base_weight, self.config.max_position_pct)
        target_value = total * weight
        target_shares = target_value / price if price > 0 else 0.0

        return target_shares

    def get_risk_summary(self, portfolio: PortfolioState) -> dict[str, Any]:
        """Get a summary of current risk metrics."""
        return {
            "peak_equity": self._peak_equity,
            "current_drawdown": self.current_drawdown,
            "portfolio_heat": portfolio.invested_pct,
            "n_positions": len([p for p in portfolio.positions.values() if not p.is_flat]),
            "max_daily_loss": self._max_daily_loss,
            "drawdown_halt_threshold": self.config.drawdown_halt_threshold,
            "max_position_pct": self.config.max_position_pct,
        }
