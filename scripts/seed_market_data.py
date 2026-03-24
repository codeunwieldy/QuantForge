"""
Seed synthetic OHLCV market data for development.

Generates realistic random-walk price data for SPY, AAPL, MSFT, GOOGL, AMZN
covering 2018-01-01 through 2023-12-31 (~1500 trading days each).

Run inside the backend container:
    docker exec quantforge-backend-1 python /app/scripts/seed_market_data.py
"""

import os
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl

DATA_DIR = Path(os.environ.get("DATA_DIR", "/app/data/market"))

SYMBOLS = {
    "SPY":   {"start_price": 250.0, "annual_vol": 0.16, "annual_drift": 0.10},
    "AAPL":  {"start_price": 40.0,  "annual_vol": 0.28, "annual_drift": 0.22},
    "MSFT":  {"start_price": 85.0,  "annual_vol": 0.24, "annual_drift": 0.20},
    "GOOGL": {"start_price": 520.0, "annual_vol": 0.26, "annual_drift": 0.18},
    "AMZN":  {"start_price": 60.0,  "annual_vol": 0.32, "annual_drift": 0.24},
}

START_DATE = date(2018, 1, 1)
END_DATE   = date(2023, 12, 31)


def _trading_days(start: date, end: date) -> list[date]:
    """Return all weekdays between start and end (approx trading days)."""
    days = []
    cur = start
    while cur <= end:
        if cur.weekday() < 5:  # Mon–Fri
            days.append(cur)
        cur += timedelta(days=1)
    return days


def generate_ohlcv(symbol: str, cfg: dict, trading_days: list[date]) -> pl.DataFrame:
    """Generate synthetic OHLCV using geometric Brownian motion."""
    rng = np.random.default_rng(seed=abs(hash(symbol)) % (2**32))

    n = len(trading_days)
    dt = 1 / 252

    drift = (cfg["annual_drift"] - 0.5 * cfg["annual_vol"] ** 2) * dt
    vol   = cfg["annual_vol"] * np.sqrt(dt)

    log_returns = drift + vol * rng.standard_normal(n)
    prices = cfg["start_price"] * np.exp(np.cumsum(log_returns))

    # Intraday spread: high/low around close, open near prev close
    daily_range_pct = rng.uniform(0.003, 0.025, n)
    opens  = np.zeros(n)
    opens[0] = prices[0] * rng.uniform(0.998, 1.002)
    opens[1:] = prices[:-1] * rng.uniform(0.997, 1.003, n - 1)

    lows   = prices * (1 - daily_range_pct * rng.uniform(0.3, 0.7, n))
    highs  = prices * (1 + daily_range_pct * rng.uniform(0.3, 0.7, n))

    # Ensure open is within high/low
    opens = np.clip(opens, lows, highs)

    # Volume: log-normal around a base volume
    base_vol = 50_000_000 if symbol == "SPY" else 20_000_000
    volumes = (rng.lognormal(mean=0, sigma=0.4, size=n) * base_vol).astype(int)

    return pl.DataFrame({
        "date":         trading_days,
        "symbol":       [symbol] * n,
        "open":         opens.tolist(),
        "high":         highs.tolist(),
        "low":          lows.tolist(),
        "close":        prices.tolist(),
        "volume":       volumes.tolist(),
        "adj_close":    prices.tolist(),
        "adj_factor":   [1.0] * n,
        "dividend":     [0.0] * n,
        "split_factor": [1.0] * n,
    }).with_columns(pl.col("date").cast(pl.Date))


def seed():
    trading_days = _trading_days(START_DATE, END_DATE)
    print(f"Trading days: {len(trading_days)} ({trading_days[0]} to {trading_days[-1]})")

    for symbol, cfg in SYMBOLS.items():
        out_path = DATA_DIR / symbol / "1d" / "data.parquet"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        df = generate_ohlcv(symbol, cfg, trading_days)
        df.write_parquet(str(out_path), compression="zstd")

        size_kb = out_path.stat().st_size // 1024
        print(f"  {symbol}: {len(df)} rows -> {out_path} ({size_kb} KB)")

    print(f"\nSeeded {len(SYMBOLS)} symbols into {DATA_DIR}")


if __name__ == "__main__":
    seed()
