# QuantForge Strategy SDK

## Overview

Strategies in QuantForge are Python classes that inherit from `BaseStrategy`. They define how to generate trading signals and optionally how to size positions.

## Quick Start

```python
from engine.strategy.ir import BaseStrategy, SignalFrame, StrategyData

class MyStrategy(BaseStrategy):
    """Simple moving average crossover strategy."""

    fast_period: int = 10
    slow_period: int = 30
    warmup_period: int = 30
    entry_threshold: float = 0.001
    exit_threshold: float = -0.001

    def generate_signals(self, data: StrategyData) -> SignalFrame:
        ohlcv = data.ohlcv
        if len(ohlcv) < self.slow_period:
            return SignalFrame(signal={data.symbol: 0.0})

        closes = ohlcv["close"]
        fast_ma = closes.rolling_mean(self.fast_period)
        slow_ma = closes.rolling_mean(self.slow_period)

        idx = min(data.current_bar_idx, len(closes) - 1)
        fast_val = float(fast_ma[idx]) if fast_ma[idx] is not None else 0.0
        slow_val = float(slow_ma[idx]) if slow_ma[idx] is not None else 0.0

        signal = (fast_val - slow_val) / slow_val if slow_val > 0 else 0.0
        return SignalFrame(signal={data.symbol: signal})
```

## BaseStrategy API

### Required Methods

#### `generate_signals(self, data: StrategyData) -> SignalFrame`
Called once per bar per symbol. Returns a signal value between -1.0 and 1.0:
- Positive values indicate bullish signals (buy)
- Negative values indicate bearish signals (sell)
- Zero indicates no signal (hold)

### Optional Methods

#### `size_positions(self, signals: SignalFrame, portfolio_state: PortfolioState) -> AllocationFrame`
Override to implement custom position sizing. By default, signals are normalized and sized proportionally to the signal strength.

### Class Attributes

Define strategy parameters as class attributes with type annotations and default values:

```python
class MyStrategy(BaseStrategy):
    fast_period: int = 10        # Parameters with defaults
    slow_period: int = 30
    warmup_period: int = 30      # Required: number of bars before signals are valid
    entry_threshold: float = 0.0 # Signal threshold for entering positions
    exit_threshold: float = 0.0  # Signal threshold for exiting positions
```

## Data Types

### StrategyData
```python
@dataclass
class StrategyData:
    symbol: str                    # Current symbol being evaluated
    ohlcv: polars.DataFrame        # OHLCV data up to current bar
    current_bar_idx: int           # Index of the current bar
    current_date: str              # Current date string
    portfolio_state: PortfolioState # Current portfolio state
```

### SignalFrame
```python
@dataclass
class SignalFrame:
    signal: dict[str, float]       # {symbol: signal_value}
```

### AllocationFrame
```python
@dataclass
class AllocationFrame:
    target_weights: dict[str, float]  # {symbol: target_portfolio_weight}
```

## Technical Indicators

The `engine.strategy.features` module provides a comprehensive library of technical indicators:

### Moving Averages
- `sma(series, period)` - Simple Moving Average
- `ema(series, period)` - Exponential Moving Average
- `wma(series, period)` - Weighted Moving Average

### Momentum
- `rsi(series, period)` - Relative Strength Index (0-100)
- `macd(series, fast, slow, signal)` - MACD (returns line, signal, histogram)
- `stochastic(high, low, close, k_period, d_period)` - Stochastic Oscillator
- `williams_r(high, low, close, period)` - Williams %R
- `adx(high, low, close, period)` - Average Directional Index

### Volatility
- `bollinger_bands(series, period, std_dev)` - Returns upper, middle, lower bands
- `atr(high, low, close, period)` - Average True Range

### Volume
- `vwap(high, low, close, volume)` - Volume-Weighted Average Price

## Signal Processing

The `engine.strategy.signals` module provides signal processing utilities:

```python
from engine.strategy.signals import SignalProcessor

processor = SignalProcessor()

# Normalize signals to [-1, 1]
normalized = processor.normalize(raw_signals)

# Rank signals cross-sectionally
ranked = processor.rank(signals)

# Winsorize extreme values
clipped = processor.winsorize(signals, lower=0.05, upper=0.95)

# Decay old signals
decayed = processor.decay(signals, half_life=5)

# Combine multiple signal sources
combined = processor.combine([signal_a, signal_b], weights=[0.6, 0.4])

# Filter by minimum absolute threshold
filtered = processor.filter(signals, min_threshold=0.01)

# Apply cooldown after trade
cooled = processor.cooldown(signals, last_trade_dates, min_bars=5)
```

## Security Restrictions

The strategy compiler enforces security through AST analysis:

### Blocked Imports
- `os`, `sys`, `subprocess`, `shutil`, `socket`, `http`, `urllib`
- `importlib`, `ctypes`, `pickle`, `shelve`, `tempfile`
- `multiprocessing`, `threading`, `signal`, `code`, `compile`

### Blocked Builtins
- `exec`, `eval`, `compile`, `__import__`
- `open`, `input`, `exit`, `quit`
- `globals`, `locals`, `vars`, `dir`
- `getattr`, `setattr`, `delattr`

### Allowed
- All `math`, `numpy`, `scipy`, `polars` functions
- Standard data structures (lists, dicts, tuples)
- Type annotations and dataclasses
- The full `engine.strategy` module

## Configuration Parameters

When running a backtest, these parameters control execution:

| Parameter | Type | Description |
|-----------|------|-------------|
| `start_date` | str | Backtest start date (YYYY-MM-DD) |
| `end_date` | str | Backtest end date |
| `symbols` | list[str] | Universe of symbols to trade |
| `initial_capital` | float | Starting capital in USD |
| `benchmark_symbol` | str | Benchmark for relative metrics |
| `frequency` | str | Bar frequency (1d, 1h, etc.) |
| `commission_model` | str | fixed, per_share, percentage |
| `commission_value` | float | Commission amount |
| `slippage_model` | str | fixed (bps), volume_share, spread |
| `slippage_value` | float | Slippage amount |
| `max_position_pct` | float | Max single position as % of portfolio |
| `max_portfolio_heat` | float | Max total exposure |
| `drawdown_halt_threshold` | float | Stop trading if drawdown exceeds this |
| `allow_short` | bool | Enable short selling |

## Decision Trace Gates

Every bar evaluates 12 sequential gates. If any gate fails, subsequent gates are not evaluated:

1. **universe_filter** - Is the symbol in the tradeable universe?
2. **data_availability** - Is OHLCV data available for this bar?
3. **warmup_period** - Have enough bars passed for indicator calculation?
4. **signal_evaluation** - Did the strategy produce a valid signal?
5. **signal_threshold** - Does the signal exceed the entry/exit threshold?
6. **position_limit** - Would this trade violate max position size?
7. **portfolio_heat** - Would total exposure exceed the heat limit?
8. **drawdown_gate** - Is the portfolio drawdown below the halt threshold?
9. **risk_gate** - Do additional risk checks pass (sector, volatility)?
10. **execution_check** - Can the order be executed (liquidity, market hours)?
11. **order_submitted** - Was the order successfully submitted?
12. **fill_result** - Was the order filled (and at what price/slippage)?

Each gate result includes: `passed` (bool), `reason` (str), `value` (optional float), `threshold` (optional float), and `metadata` (optional dict).
