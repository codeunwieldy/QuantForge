# QuantForge Architecture

## System Overview

QuantForge is a full-stack quantitative backtesting platform with a Python backend, Next.js frontend, and async task execution via Celery.

```
                    +-----------+
                    |  Frontend |
                    | (Next.js) |
                    +-----+-----+
                          |
                    HTTP / WebSocket
                          |
                    +-----+-----+
                    |  Backend   |
                    | (FastAPI)  |
                    +-----+-----+
                          |
              +-----------+-----------+
              |                       |
        +-----+-----+          +-----+-----+
        | PostgreSQL |          |   Redis    |
        | (metadata) |          | (pub/sub)  |
        +-----------+          +-----+-----+
                                      |
                                +-----+-----+
                                |   Celery   |
                                |  Worker(s) |
                                +-----+-----+
                                      |
                                +-----+-----+
                                |  Engine +  |
                                | Analytics  |
                                +-----+-----+
                                      |
                                +-----+-----+
                                |  DuckDB /  |
                                |  Parquet   |
                                +-----------+
```

## Backend Architecture

### Layers

1. **API Layer** (`app/api/`) - FastAPI routes, request/response schemas, authentication
2. **Service Layer** (`app/services/`) - Business logic, orchestration
3. **Infrastructure Layer** (`app/infrastructure/`) - Database, Redis, storage, LLM client
4. **Engine Layer** (`engine/`) - Core backtesting engine, completely independent of the web layer

### Request Flow

```
HTTP Request
  -> FastAPI Router
    -> Pydantic Schema Validation
      -> Dependency Injection (auth, DB session)
        -> Service Layer
          -> Database / Engine / External APIs
        <- Response Schema
      <- JSON Response
    <- HTTP Response
```

### Async Architecture

Backtests are executed asynchronously:

1. User submits backtest via POST `/api/v1/backtests/run`
2. Backend creates a Backtest record (status: pending) and dispatches a Celery task
3. Returns the backtest ID immediately
4. Frontend connects to WebSocket at `/ws/backtest/{id}`
5. Celery worker picks up the task, runs the engine
6. Worker publishes progress updates to Redis pub/sub
7. WebSocket handler forwards Redis messages to connected clients
8. On completion, worker updates the database record and stores results to Parquet

## Engine Architecture

### Three Simulation Modes

#### Vectorized Engine
- Processes all bars in a single pass using Polars columnar operations
- Fastest mode, suitable for most signal-based strategies
- Computes signals for all dates, then simulates execution sequentially
- Decision traces generated per-bar

#### Event-Driven Engine
- Uses an event queue with four event types: Market, Signal, Order, Fill
- Each bar generates a MarketEvent, which triggers signal generation
- Signals generate OrderEvents, which are processed through fill simulation
- Most flexible, supports complex order types and multi-asset interactions

#### Market Replay Engine
- Simulates a full order book with bid/ask levels
- Supports limit orders, partial fills, and queue position
- Most realistic for strategies sensitive to market microstructure
- Uses SimulatedOrderBook class for each symbol

### Decision Trace System

The 12-gate decision pipeline is the core of QuantForge's auditability:

```
Bar Data -> [Gate 1: Universe] -> [Gate 2: Data] -> [Gate 3: Warmup]
  -> [Gate 4: Signal] -> [Gate 5: Threshold] -> [Gate 6: Position Limit]
  -> [Gate 7: Portfolio Heat] -> [Gate 8: Drawdown] -> [Gate 9: Risk]
  -> [Gate 10: Execution] -> [Gate 11: Order] -> [Gate 12: Fill]
```

Each gate produces a `GateResult` with:
- `gate_name`: One of the 12 named gates
- `passed`: Boolean
- `reason`: Human-readable explanation
- `value`: Current value being checked (optional)
- `threshold`: Threshold value (optional)
- `metadata`: Additional context (optional)

Traces are serialized to Parquet using Polars for efficient storage and querying of 100K+ rows.

### Analytics Pipeline

```
Backtest Results (Parquet)
  -> Performance Metrics (30+ metrics)
  -> Factor Analytics (IC, quantile returns)
  -> Execution Analytics (slippage, fill rates)
  -> Robustness Tests (DSR, PBO, Monte Carlo, Walk-Forward)
  -> Capacity Estimation
  -> Tear Sheet Generation
```

### Strategy Compiler

The compiler pipeline:

1. **Parse**: Python AST parsing of source code
2. **Security Check**: Walk AST tree, flag dangerous imports/builtins/attributes
3. **Sandbox Execute**: Run in restricted namespace to instantiate the class
4. **Extract IR**: Pull out class name, parameters, warmup period
5. **Validate**: Ensure `generate_signals` method exists with correct signature

## Frontend Architecture

### State Management

- **Zustand** for UI state (sidebar, theme, explain drawer)
- **TanStack Query** for all server state (strategies, backtests, results)
- No prop drilling for global state; components access stores directly

### Component Hierarchy

```
RootLayout
  -> Providers (QueryClient, TooltipProvider)
    -> AppShell
      -> Sidebar (navigation)
      -> Header (user menu)
      -> Page Content
        -> Dashboard | Strategies | Backtests | Experiments | Data
```

### Data Flow

```
User Action
  -> TanStack Query Mutation
    -> API Client (fetch)
      -> Backend
    <- Response
  -> Query Cache Update
  -> Component Re-render
```

### Real-time Updates

```
BacktestProgress component
  -> useBacktestProgress hook
    -> BacktestWebSocket class
      -> WebSocket connection to /ws/backtest/{id}
        <- Progress events from Redis pub/sub
      -> State updates (progress, status, message)
    <- Component re-renders with new progress
```

## Data Storage

### PostgreSQL
- User accounts and authentication
- Strategy metadata and source code
- Backtest configuration and status
- Experiment definitions

### Parquet Files (via StorageManager)
- OHLCV market data (partitioned by symbol)
- Backtest results (equity curves, metrics)
- Decision traces (per-backtest)
- Trade records

### Redis
- Celery task queue and results backend
- Pub/sub for real-time backtest progress
- Session/token caching (optional)

## Security

### Authentication
- JWT-based with access/refresh token pattern
- Passwords hashed with bcrypt
- Tokens stored in localStorage (frontend)

### Strategy Sandboxing
- AST-based security analysis before execution
- Blocked dangerous imports, builtins, and attribute access
- Execution in restricted namespace
- No file system or network access from strategies

### API Security
- CORS configuration
- Rate limiting (configurable)
- Input validation via Pydantic schemas
- SQL injection prevention via SQLAlchemy ORM
