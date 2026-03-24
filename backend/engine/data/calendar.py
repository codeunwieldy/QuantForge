"""Trading calendar utilities."""

from datetime import date, timedelta
from typing import Optional

import polars as pl


class TradingCalendar:
    """Trading calendar for US equity markets.

    Handles business days, market holidays, and half days.
    """

    # Major US market holidays (fixed dates or rules)
    FIXED_HOLIDAYS = {
        (1, 1),   # New Year's Day
        (7, 4),   # Independence Day
        (12, 25), # Christmas
    }

    def __init__(self, custom_holidays: Optional[list[date]] = None):
        self._custom_holidays: set[date] = set(custom_holidays or [])
        self._trading_days_cache: dict[int, list[date]] = {}

    def is_weekend(self, dt: date) -> bool:
        """Check if a date is a weekend."""
        return dt.weekday() >= 5

    def is_holiday(self, dt: date) -> bool:
        """Check if a date is a market holiday."""
        if dt in self._custom_holidays:
            return True

        # Check fixed holidays
        if (dt.month, dt.day) in self.FIXED_HOLIDAYS:
            return True

        # If holiday falls on Saturday, Friday before is observed
        # If holiday falls on Sunday, Monday after is observed
        for month, day in self.FIXED_HOLIDAYS:
            try:
                holiday = date(dt.year, month, day)
            except ValueError:
                continue
            if holiday.weekday() == 5:  # Saturday
                if dt == holiday - timedelta(days=1):
                    return True
            elif holiday.weekday() == 6:  # Sunday
                if dt == holiday + timedelta(days=1):
                    return True

        # Martin Luther King Jr. Day - 3rd Monday in January
        if dt.month == 1 and dt.weekday() == 0:
            if 15 <= dt.day <= 21:
                return True

        # Presidents' Day - 3rd Monday in February
        if dt.month == 2 and dt.weekday() == 0:
            if 15 <= dt.day <= 21:
                return True

        # Memorial Day - last Monday in May
        if dt.month == 5 and dt.weekday() == 0:
            if dt.day >= 25:
                return True

        # Labor Day - 1st Monday in September
        if dt.month == 9 and dt.weekday() == 0:
            if dt.day <= 7:
                return True

        # Thanksgiving - 4th Thursday in November
        if dt.month == 11 and dt.weekday() == 3:
            if 22 <= dt.day <= 28:
                return True

        return False

    def is_trading_day(self, dt: date) -> bool:
        """Check if a date is a trading day."""
        return not self.is_weekend(dt) and not self.is_holiday(dt)

    def get_trading_days(self, start_date: date, end_date: date) -> list[date]:
        """Get all trading days within a date range."""
        days = []
        current = start_date
        while current <= end_date:
            if self.is_trading_day(current):
                days.append(current)
            current += timedelta(days=1)
        return days

    def next_trading_day(self, dt: date) -> date:
        """Get the next trading day after the given date."""
        current = dt + timedelta(days=1)
        while not self.is_trading_day(current):
            current += timedelta(days=1)
        return current

    def prev_trading_day(self, dt: date) -> date:
        """Get the previous trading day before the given date."""
        current = dt - timedelta(days=1)
        while not self.is_trading_day(current):
            current -= timedelta(days=1)
        return current

    def trading_days_between(self, start_date: date, end_date: date) -> int:
        """Count the number of trading days between two dates (exclusive)."""
        return len(self.get_trading_days(start_date, end_date))

    def offset_trading_days(self, dt: date, n: int) -> date:
        """Offset a date by N trading days (positive = forward, negative = backward)."""
        current = dt
        direction = 1 if n >= 0 else -1
        remaining = abs(n)

        while remaining > 0:
            current += timedelta(days=direction)
            if self.is_trading_day(current):
                remaining -= 1

        return current

    def get_month_end_trading_days(self, start_date: date, end_date: date) -> list[date]:
        """Get the last trading day of each month within the date range."""
        trading_days = self.get_trading_days(start_date, end_date)
        if not trading_days:
            return []

        month_ends = []
        for i, day in enumerate(trading_days):
            if i == len(trading_days) - 1:
                month_ends.append(day)
            elif trading_days[i + 1].month != day.month:
                month_ends.append(day)

        return month_ends
