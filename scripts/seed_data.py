"""Seed market data for development and testing.

Generates synthetic OHLCV data for several symbols.
"""

import os
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl


def generate_ohlcv(
    symbol: str,
    start_date: date,
    end_date: date,
    initial_price: float = 100.0,
    daily_vol: float = 0.02,
    drift: float = 0.0003,
) -> pl.DataFrame:
    """Generate synthetic OHLCV data for a symbol."""
    np.random.seed(hash(symbol) % 2**31)

    current = start_date
    rows = []
    price = initial_price

    while current <= end_date:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        daily_return = np.random.normal(drift, daily_vol)
        price *= (1 + daily_return)

        intraday_vol = abs(np.random.normal(0, 0.008))
        open_p = price * (1 + np.random.uniform(-0.003, 0.003))
        high_p = max(open_p, price) * (1 + intraday_vol)
        low_p = min(open_p, price) * (1 - intraday_vol)
        close_p = price
        volume = int(np.random.lognormal(16, 0.5))

        # Occasional dividend
        dividend = 0.0
        if current.month in (3, 6, 9, 12) and current.day == 15:
            dividend = round(price * 0.005, 4)

        rows.append({
            "date": current,
            "open": round(open_p, 2),
            "high": round(high_p, 2),
            "low": round(low_p, 2),
            "close": round(close_p, 2),
            "volume": volume,
            "adj_close": round(close_p, 2),
            "adj_factor": 1.0,
            "dividend": dividend,
            "split_factor": 1.0,
        })

        current += timedelta(days=1)

    return pl.DataFrame(rows)


def main():
    data_dir = Path(os.environ.get("MARKET_DATA_DIR", "./data/market"))

    symbols = {
        "AAPL": (300.0, 0.018, 0.0005),
        "MSFT": (160.0, 0.017, 0.0004),
        "GOOGL": (1400.0, 0.020, 0.0003),
        "AMZN": (3000.0, 0.022, 0.0004),
        "META": (200.0, 0.025, 0.0002),
        "NVDA": (250.0, 0.030, 0.0008),
        "TSLA": (400.0, 0.035, 0.0003),
        "JPM": (130.0, 0.015, 0.0003),
        "V": (200.0, 0.014, 0.0004),
        "JNJ": (150.0, 0.012, 0.0002),
    }

    start_date = date(2018, 1, 2)
    end_date = date(2024, 12, 31)

    print(f"Generating seed data for {len(symbols)} symbols...")
    print(f"Date range: {start_date} to {end_date}")
    print(f"Output directory: {data_dir}")

    for symbol, (init_price, vol, drift) in symbols.items():
        df = generate_ohlcv(symbol, start_date, end_date, init_price, vol, drift)

        output_path = data_dir / symbol / "1d" / "data.parquet"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(str(output_path), compression="zstd")

        print(f"  {symbol}: {len(df)} rows, {os.path.getsize(output_path):,} bytes")

    print("\nSeed data generation complete.")


if __name__ == "__main__":
    main()
