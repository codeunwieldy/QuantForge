"""Short borrow cost model."""

from typing import Optional


class BorrowCostModel:
    """Models the cost of borrowing shares for short selling.

    Applies an annualized borrow rate to short positions daily.
    Optionally restricts borrowing based on availability.
    """

    def __init__(
        self,
        annualized_rate_bps: float = 50.0,
        hard_to_borrow_symbols: Optional[set[str]] = None,
        hard_to_borrow_rate_bps: float = 300.0,
    ):
        self.annualized_rate_bps = annualized_rate_bps
        self.hard_to_borrow_symbols = hard_to_borrow_symbols or set()
        self.hard_to_borrow_rate_bps = hard_to_borrow_rate_bps
        self._unavailable_symbols: set[str] = set()

    def set_unavailable(self, symbols: set[str]) -> None:
        """Set symbols that are unavailable for borrowing."""
        self._unavailable_symbols = symbols

    def is_available(self, symbol: str) -> bool:
        """Check if a symbol is available for borrowing."""
        return symbol.upper() not in self._unavailable_symbols

    def is_hard_to_borrow(self, symbol: str) -> bool:
        """Check if a symbol is in the hard-to-borrow list."""
        return symbol.upper() in self.hard_to_borrow_symbols

    def compute_daily_cost(self, symbol: str, market_value: float) -> float:
        """Compute the daily borrow cost for a short position.

        Args:
            symbol: The stock symbol.
            market_value: Absolute market value of the short position.

        Returns:
            Daily borrow cost in dollars (positive number).
        """
        if market_value <= 0:
            return 0.0

        if self.is_hard_to_borrow(symbol):
            rate_bps = self.hard_to_borrow_rate_bps
        else:
            rate_bps = self.annualized_rate_bps

        # Convert annual rate to daily
        daily_rate = rate_bps / 10_000 / 365
        return abs(market_value) * daily_rate

    def compute_period_cost(
        self, symbol: str, market_value: float, n_days: int
    ) -> float:
        """Compute borrow cost over multiple days."""
        daily = self.compute_daily_cost(symbol, market_value)
        return daily * n_days
