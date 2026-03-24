# QuantForge API Reference

Base URL: `http://localhost:8000/api/v1`

All endpoints except auth require a Bearer token in the `Authorization` header.

## Authentication

### POST /auth/register
Create a new user account.

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "securePassword123",
  "display_name": "John Doe"
}
```

**Response (201):**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "display_name": "John Doe"
  }
}
```

### POST /auth/login
Authenticate and receive tokens.

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "securePassword123"
}
```

### GET /auth/me
Get the current authenticated user's profile.

### POST /auth/refresh
Refresh an expired access token.

**Request Body:**
```json
{
  "refresh_token": "eyJ..."
}
```

## Strategies

### GET /strategies/
List all strategies for the authenticated user.

**Query Parameters:**
- `page` (int, default 1)
- `page_size` (int, default 20)

**Response:**
```json
{
  "items": [
    {
      "id": "uuid",
      "name": "SMA Crossover",
      "description": "Moving average crossover strategy",
      "source_type": "python",
      "version": 1,
      "created_at": "2024-01-01T00:00:00Z",
      "updated_at": "2024-01-01T00:00:00Z"
    }
  ],
  "total": 5,
  "page": 1,
  "page_size": 20,
  "total_pages": 1
}
```

### POST /strategies/
Create a new strategy.

**Request Body:**
```json
{
  "name": "My Strategy",
  "description": "A momentum strategy",
  "source_type": "python",
  "source_code": "from engine.strategy.ir import BaseStrategy..."
}
```

### GET /strategies/{id}
Get a strategy by ID, including full source code.

### PUT /strategies/{id}
Update a strategy. Increments version automatically.

### DELETE /strategies/{id}
Delete a strategy and all associated backtests.

### POST /strategies/{id}/compile
Compile a strategy from source code to intermediate representation (IR). Validates syntax, checks for dangerous imports/builtins, and attempts to instantiate the strategy class.

**Response (200):**
```json
{
  "success": true,
  "ir": {
    "class_name": "MyStrategy",
    "parameters": {
      "fast_period": 10,
      "slow_period": 30
    },
    "warmup_period": 30
  },
  "errors": [],
  "warnings": []
}
```

### POST /strategies/{id}/clone
Clone a strategy with a new name.

## Backtests

### POST /backtests/run
Start a new backtest. Runs asynchronously via Celery.

**Request Body:**
```json
{
  "strategy_id": "uuid",
  "engine": "vectorized",
  "config": {
    "start_date": "2020-01-02",
    "end_date": "2023-12-31",
    "symbols": ["AAPL", "MSFT"],
    "initial_capital": 1000000,
    "benchmark_symbol": "SPY",
    "frequency": "1d",
    "commission_model": "per_share",
    "commission_value": 0.005,
    "slippage_model": "fixed",
    "slippage_value": 5.0,
    "max_position_pct": 0.10,
    "max_portfolio_heat": 1.0,
    "drawdown_halt_threshold": 0.25,
    "max_sector_concentration": 0.30,
    "allow_short": false,
    "borrow_rate_bps": 50
  }
}
```

**Engine options:** `vectorized`, `event_driven`, `market_replay`

### GET /backtests/
List backtests with pagination and filters.

**Query Parameters:**
- `page`, `page_size`
- `strategy_id` (optional filter)
- `status` (optional: pending, running, completed, failed, cancelled)

### GET /backtests/{id}
Get backtest metadata and status.

### GET /backtests/{id}/results
Get full results including equity curve, metrics, monthly returns, drawdown series.

### GET /backtests/{id}/trades
Get individual trade records with pagination.

### GET /backtests/{id}/traces
Get decision trace records with pagination and filtering.

**Query Parameters:**
- `page`, `page_size`
- `symbol` (filter by symbol)
- `date` (filter by specific date)
- `action` (filter: buy, sell, hold)

### DELETE /backtests/{id}
Cancel or delete a backtest.

## Explanations (AI)

### POST /explanations/
Request an AI explanation for a specific decision trace. Uses ChatGPT to analyze the gate results and explain why a decision was made.

**Request Body:**
```json
{
  "backtest_id": "uuid",
  "date": "2023-06-15",
  "symbol": "AAPL"
}
```

**Response:**
```json
{
  "backtest_id": "uuid",
  "date": "2023-06-15",
  "symbol": "AAPL",
  "action": "buy",
  "explanation": "The strategy decided to buy AAPL on this date because...",
  "gates_summary": {
    "universe_filter": true,
    "data_availability": true,
    "signal_evaluation": true,
    "signal_threshold": true,
    "position_limit": true,
    "portfolio_heat": true,
    "drawdown_gate": true,
    "risk_gate": true,
    "execution_check": true,
    "order_submitted": true,
    "fill_result": true
  }
}
```

## Analytics

### GET /analytics/{backtest_id}/tearsheet
Full performance tear sheet with 30+ metrics.

### GET /analytics/{backtest_id}/factor
Factor analytics: IC, ICIR, quantile returns, turnover, decay.

### GET /analytics/{backtest_id}/execution
Execution analytics: slippage distribution, fill rates, participation.

### GET /analytics/{backtest_id}/robustness
Anti-overfitting metrics: Deflated Sharpe Ratio, PBO, Monte Carlo, Walk-Forward.

**Query Parameters:**
- `n_trials` (int, default 1): Number of Monte Carlo trials.

## Experiments

### POST /experiments/sweep
Run a parameter grid search.

**Request Body:**
```json
{
  "strategy_id": "uuid",
  "parameters": {
    "fast_period": {"min": 5, "max": 20, "step": 5},
    "slow_period": {"min": 20, "max": 60, "step": 10}
  },
  "config": { ... },
  "metric": "sharpe_ratio"
}
```

### POST /experiments/walk-forward
Run walk-forward optimization.

### GET /experiments/{id}
Get experiment results.

## WebSocket

### ws://localhost:8000/ws/backtest/{backtest_id}
Real-time progress updates for a running backtest.

**Events:**
```json
{"type": "progress", "progress": 0.45, "message": "Processing bar 450/1000"}
{"type": "completed", "results_summary": {"total_return": 0.23, "sharpe_ratio": 1.5, "max_drawdown": -0.12, "total_trades": 47}}
{"type": "error", "message": "Strategy execution failed: ..."}
```

## Data

### GET /data/symbols
List all available symbols in the data store.

### GET /data/ohlcv
Preview OHLCV data.

**Query Parameters:**
- `symbols` (comma-separated)
- `start_date`
- `end_date`

### GET /data/snapshots
List data snapshots.

## Error Responses

All errors follow this format:
```json
{
  "error": "Error message",
  "detail": "Additional context"
}
```

**Status Codes:**
- 400: Bad request (validation error)
- 401: Unauthorized (missing/invalid token)
- 403: Forbidden (insufficient permissions)
- 404: Resource not found
- 422: Unprocessable entity
- 500: Internal server error
