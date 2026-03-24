"""Technical indicator and feature computation library."""

from typing import Optional

import numpy as np
import polars as pl


def sma(series: pl.Series, period: int) -> pl.Series:
    """Simple Moving Average."""
    return series.rolling_mean(period)


def ema(series: pl.Series, period: int) -> pl.Series:
    """Exponential Moving Average."""
    return series.ewm_mean(span=period, adjust=False)


def rsi(close: pl.Series, period: int = 14) -> pl.Series:
    """Relative Strength Index."""
    delta = close.diff()
    gain = delta.map_elements(lambda x: max(x, 0.0) if x is not None else 0.0, return_dtype=pl.Float64)
    loss = delta.map_elements(lambda x: abs(min(x, 0.0)) if x is not None else 0.0, return_dtype=pl.Float64)

    avg_gain = gain.ewm_mean(span=period, adjust=False)
    avg_loss = loss.ewm_mean(span=period, adjust=False)

    rs = avg_gain / avg_loss.map_elements(lambda x: max(x, 1e-10), return_dtype=pl.Float64)
    return pl.Series("rsi", 100.0 - (100.0 / (1.0 + rs)))


def macd(
    close: pl.Series,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9,
) -> tuple[pl.Series, pl.Series, pl.Series]:
    """MACD (Moving Average Convergence Divergence).

    Returns (macd_line, signal_line, histogram).
    """
    fast_ema = ema(close, fast_period)
    slow_ema = ema(close, slow_period)
    macd_line = fast_ema - slow_ema
    signal_line = ema(macd_line, signal_period)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def bollinger_bands(
    close: pl.Series, period: int = 20, std_dev: float = 2.0
) -> tuple[pl.Series, pl.Series, pl.Series]:
    """Bollinger Bands.

    Returns (upper_band, middle_band, lower_band).
    """
    middle = sma(close, period)
    rolling_std = close.rolling_std(period)
    upper = middle + (rolling_std * std_dev)
    lower = middle - (rolling_std * std_dev)
    return upper, middle, lower


def atr(
    high: pl.Series, low: pl.Series, close: pl.Series, period: int = 14
) -> pl.Series:
    """Average True Range."""
    prev_close = close.shift(1)

    tr_values = []
    high_list = high.to_list()
    low_list = low.to_list()
    prev_close_list = prev_close.to_list()

    for i in range(len(high_list)):
        if i == 0 or prev_close_list[i] is None:
            tr_values.append(high_list[i] - low_list[i] if high_list[i] is not None and low_list[i] is not None else 0.0)
        else:
            h_l = high_list[i] - low_list[i]
            h_pc = abs(high_list[i] - prev_close_list[i])
            l_pc = abs(low_list[i] - prev_close_list[i])
            tr_values.append(max(h_l, h_pc, l_pc))

    tr = pl.Series("tr", tr_values)
    return ema(tr, period)


def stochastic(
    high: pl.Series, low: pl.Series, close: pl.Series,
    k_period: int = 14, d_period: int = 3,
) -> tuple[pl.Series, pl.Series]:
    """Stochastic Oscillator.

    Returns (%K, %D).
    """
    lowest_low = low.rolling_min(k_period)
    highest_high = high.rolling_max(k_period)

    denominator = highest_high - lowest_low
    denominator = denominator.map_elements(lambda x: max(x, 1e-10) if x is not None else 1e-10, return_dtype=pl.Float64)

    k = ((close - lowest_low) / denominator) * 100
    d = sma(k, d_period)
    return k, d


def williams_r(
    high: pl.Series, low: pl.Series, close: pl.Series, period: int = 14
) -> pl.Series:
    """Williams %R."""
    highest_high = high.rolling_max(period)
    lowest_low = low.rolling_min(period)

    denominator = highest_high - lowest_low
    denominator = denominator.map_elements(lambda x: max(x, 1e-10) if x is not None else 1e-10, return_dtype=pl.Float64)

    return ((highest_high - close) / denominator) * -100


def adx(
    high: pl.Series, low: pl.Series, close: pl.Series, period: int = 14
) -> pl.Series:
    """Average Directional Index."""
    tr_series = atr(high, low, close, period=1)

    high_diff = high.diff()
    low_diff = low.shift(1) - low  # Note: +DM uses (high - prev_high), -DM uses (prev_low - low)

    high_list = high_diff.to_list()
    low_list = low_diff.to_list()

    plus_dm = []
    minus_dm = []
    for i in range(len(high_list)):
        h = high_list[i] if high_list[i] is not None else 0.0
        l_val = low_list[i] if low_list[i] is not None else 0.0
        if h > l_val and h > 0:
            plus_dm.append(h)
        else:
            plus_dm.append(0.0)
        if l_val > h and l_val > 0:
            minus_dm.append(l_val)
        else:
            minus_dm.append(0.0)

    plus_dm_series = ema(pl.Series(plus_dm), period)
    minus_dm_series = ema(pl.Series(minus_dm), period)

    tr_smooth = ema(tr_series, period)
    tr_safe = tr_smooth.map_elements(lambda x: max(x, 1e-10) if x is not None else 1e-10, return_dtype=pl.Float64)

    plus_di = (plus_dm_series / tr_safe) * 100
    minus_di = (minus_dm_series / tr_safe) * 100

    di_sum = plus_di + minus_di
    di_sum_safe = di_sum.map_elements(lambda x: max(x, 1e-10) if x is not None else 1e-10, return_dtype=pl.Float64)
    dx = (abs(plus_di - minus_di) / di_sum_safe) * 100

    return ema(dx, period)


def vwap(
    high: pl.Series, low: pl.Series, close: pl.Series, volume: pl.Series
) -> pl.Series:
    """Volume Weighted Average Price (cumulative)."""
    typical_price = (high + low + close) / 3
    cum_tp_vol = (typical_price * volume).cum_sum()
    cum_vol = volume.cum_sum()
    cum_vol_safe = cum_vol.map_elements(lambda x: max(x, 1) if x is not None else 1, return_dtype=pl.Int64)
    return cum_tp_vol / cum_vol_safe


def returns(close: pl.Series) -> pl.Series:
    """Simple returns."""
    return close.pct_change()


def log_returns(close: pl.Series) -> pl.Series:
    """Logarithmic returns."""
    close_safe = close.map_elements(lambda x: max(x, 1e-10) if x is not None else 1e-10, return_dtype=pl.Float64)
    return close_safe.log().diff()


def volatility(close: pl.Series, period: int = 21) -> pl.Series:
    """Rolling annualized volatility."""
    rets = returns(close)
    return rets.rolling_std(period) * np.sqrt(252)


def drawdown(equity: pl.Series) -> pl.Series:
    """Compute drawdown series from equity curve."""
    peak = equity.cum_max()
    dd = (equity - peak) / peak
    return dd


def compute_all_indicators(
    df: pl.DataFrame, symbol: str
) -> dict[str, pl.Series]:
    """Compute a standard set of technical indicators for a symbol."""
    sort_col = "timestamp" if "timestamp" in df.columns else "date"
    sym_df = df.filter(pl.col("symbol") == symbol).sort(sort_col)

    if sym_df.is_empty():
        return {}

    close = sym_df["close"]
    high = sym_df["high"]
    low = sym_df["low"]
    volume = sym_df["volume"].cast(pl.Float64)

    indicators = {}

    # Moving averages
    for period in [5, 10, 20, 50, 100, 200]:
        indicators[f"sma_{period}"] = sma(close, period)
        indicators[f"ema_{period}"] = ema(close, period)

    # RSI
    indicators["rsi_14"] = rsi(close, 14)

    # MACD
    macd_line, signal_line, histogram = macd(close)
    indicators["macd"] = macd_line
    indicators["macd_signal"] = signal_line
    indicators["macd_hist"] = histogram

    # Bollinger Bands
    upper, middle, lower = bollinger_bands(close)
    indicators["bb_upper"] = upper
    indicators["bb_middle"] = middle
    indicators["bb_lower"] = lower

    # ATR
    indicators["atr_14"] = atr(high, low, close, 14)

    # Stochastic
    k, d = stochastic(high, low, close)
    indicators["stoch_k"] = k
    indicators["stoch_d"] = d

    # Volatility
    indicators["volatility_21"] = volatility(close, 21)

    # Returns
    indicators["returns_1d"] = returns(close)
    indicators["log_returns_1d"] = log_returns(close)

    return indicators
