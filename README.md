# QuantForge

Institutional-style quantitative backtesting platform with full decision-trace logging, AI explanations, and robustness analytics.

Local seeded login:

- `dev@quantforge.local / dev12345`

## Features

- Three execution modes: `vectorized`, `event_driven`, and `market_replay`
- Decision-trace logging across the full gate pipeline for every bar
- AI explanations for traces using OpenAI by default (`gpt-5.4`)
- Tear sheets with return, risk, drawdown, trade, and tail metrics
- Factor analytics including IC, ICIR, quantile returns, turnover, and decay
- Robustness analytics including DSR, PBO, walk-forward, block bootstrap, and Monte Carlo path fans
- Monaco-based strategy editor with local file import, draft validation, and saved-strategy compilation
- Async backtest execution with FastAPI, Celery, Redis, and PostgreSQL

## Stack

### Backend

- Python 3.12+
- FastAPI
- SQLAlchemy 2 async
- Celery + Redis
- PostgreSQL
- Polars, NumPy, SciPy

### Frontend

- Next.js 14 App Router
- React 18
- TypeScript
- TanStack Query
- Recharts
- Monaco Editor
- Tailwind + Radix/shadcn-style primitives

### Runtime

- Backend services run in Docker inside WSL2
- Frontend runs natively on Windows
- Results and market data are stored in `data/`

## Quick Start

This repo is most stable in a hybrid setup:

- backend in WSL2 via Docker Compose
- frontend on Windows via `next build` + `next start`

### Prerequisites

- WSL2 with Ubuntu
- Docker Engine inside Ubuntu
- Node.js 20+ on Windows
- Git on Windows

### 1. Configure environment

Copy `.env.example` to `.env` and update values as needed.

Minimum useful local settings:

```env
OPENAI_API_KEY=your-key-here
OPENAI_MODEL=gpt-5.4
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Notes:

- `OPENAI_API_KEY` is only needed for AI trace explanations.
- Backtests themselves do not require an OpenAI key.

### 2. Start backend services

From Windows:

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/QuantForge && docker compose up -d --build"
```

Or from Ubuntu:

```bash
cd /mnt/c/QuantForge
bash start.sh
```

Backend endpoints:

- API: `http://localhost:8000`
- Docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`

### 3. Start the frontend

From Windows:

```powershell
cd C:\QuantForge\frontend
npm install
npm run build
npm run start
```

Frontend:

- App: `http://localhost:3000`
- Login: `http://localhost:3000/login`

Important:

- Use `npm run build` + `npm run start` for normal local usage.
- `npm run dev` is less stable on this machine and can leave stale `_next` assets behind.

## Using the App

### Log in

Open `http://localhost:3000/login` and sign in with:

- `dev@quantforge.local`
- `dev12345`

### Verify the system quickly

1. Open `Backtests`
2. Open a completed run
3. Confirm these sections load:
   - `Overview`
   - `Trades`
   - `Decision Traces`
   - `Analytics`
   - `Robustness`

What you should see:

- Monthly return heatmap on `Overview`
- IC time series and quantile returns on `Analytics`
- Monte Carlo path fan and robustness charts on `Robustness`

### Create or import a strategy

1. Open `Strategies`
2. Click `New Strategy`
3. Either write code directly or import a local `.py` or `.yaml` file
4. Use `Validate Draft`
5. Save the strategy
6. Compile the saved strategy
7. Launch a backtest

The editor now includes:

- local file import
- import review
- detected parameters/imports
- draft validation before save

### Trade drilldown chart

Each row in the `Trades` tab links to a trade-detail page with:

- full-session candlestick data
- entry and exit markers
- strategy overlays and callouts
- session-only drawing tools

For opening-range trades this view can also show FVG zones, EMA overlays, and reference levels when the underlying data is available.

## Local Development

### Backend without Docker

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Start a worker separately:

```bash
cd backend
celery -A workers.celery_app worker -l info --concurrency=4
```

### Frontend

```powershell
cd C:\QuantForge\frontend
npm install
npm run build
npm run start
```

## Troubleshooting

### Frontend styles/chunks fail with `_next/static` 400 or 404

This usually means a stale `next start` process is serving an older build manifest.

Fix:

```powershell
taskkill /IM node.exe /F
cmd /c if exist frontend\.next rmdir /s /q frontend\.next
cd C:\QuantForge\frontend
npm run build
npm run start
```

Then close old `localhost:3000` tabs and reopen `/login`.

### Browser says `Invalid or expired token`

Your local token is stale.

Fix:

1. Open `/login`
2. Sign in again

If needed, clear the token in devtools:

```js
localStorage.removeItem("quantforge_token");
location.href = "/login";
```

### Backend is unreachable from Windows

Check:

- `http://localhost:8000/health`
- WSL is running
- Docker containers are healthy
- Windows port forwarding still points at the current WSL IP if you rely on portproxy

### AI explanation requests fail

Check:

- `OPENAI_API_KEY` is set in `.env`
- the OpenAI project has available API quota
- backend and worker were recreated after changing `.env`

Restart backend services after changing API keys:

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/QuantForge && docker compose up -d --force-recreate backend worker"
```

### Intraday backtests stay near `1%` for a while

If you choose `Massive (Polygon)` as the backtest data provider, the worker may spend time fetching intraday bars before the engine starts.

What to expect now:

- progress should advance during provider fetches instead of sitting at `0%`
- the first run for a large universe can still take time if Massive rate-limits requests
- repeated runs are faster because fetched symbol data is merged into local parquet cache

If you want the fastest reruns for research, use the Data page to pre-sync symbols first or switch the backtest provider to `local`.

## Public Repo Checklist

Before pushing this project to a public remote:

1. Keep real secrets only in `.env`, never in tracked source files.
2. Make sure `.env` is not tracked by git.
3. Do not commit local market/result/snapshot files.
4. Rotate any API key that was ever committed or pasted into a public commit history.
5. If `.env` existed in old commits, rewrite git history before publishing the repository.

This repo is configured to ignore:

- `.env` and local env variants
- local market data, results, snapshots, and parquet files
- build artifacts and local logs

If `.env` was tracked previously, untrack it once with:

```powershell
git rm --cached .env
```

## Project Structure

```text
QuantForge/
|-- backend/
|   |-- app/
|   |   |-- api/
|   |   |-- core/
|   |   |-- infrastructure/
|   |   |-- models/
|   |   |-- services/
|   |   `-- main.py
|   |-- engine/
|   |   |-- analytics/
|   |   |-- optimization/
|   |   |-- simulation/
|   |   |-- strategy/
|   |   `-- trace/
|   |-- workers/
|   `-- tests/
|-- frontend/
|   `-- src/
|       |-- app/
|       |-- components/
|       |-- hooks/
|       |-- lib/
|       `-- types/
|-- data/
|-- docs/
|-- docker-compose.yml
`-- start.sh
```

## API Overview

| Endpoint | Method | Description |
| --- | --- | --- |
| `/api/v1/auth/register` | POST | Register |
| `/api/v1/auth/login` | POST | Login and receive bearer token |
| `/api/v1/strategies/` | GET/POST | List or create strategies |
| `/api/v1/strategies/{id}` | GET/PUT/DELETE | Strategy CRUD |
| `/api/v1/strategies/preflight` | POST | Validate an unsaved draft strategy |
| `/api/v1/strategies/{id}/compile` | POST | Compile a saved strategy |
| `/api/v1/backtests/run` | POST | Start a backtest |
| `/api/v1/backtests/{id}/results` | GET | Get tear sheet and equity results |
| `/api/v1/backtests/{id}/traces` | GET | Get decision traces |
| `/api/v1/explanations/` | POST | Generate or fetch cached AI explanation |
| `/api/v1/analytics/{id}/tearsheet` | GET | Tear sheet metrics |
| `/api/v1/analytics/{id}/factor` | GET | Factor analytics |
| `/api/v1/analytics/{id}/robustness` | GET | Robustness analytics |
| `/api/v1/experiments/sweep` | POST | Parameter sweep |
| `/ws/backtest/{id}` | WebSocket | Live backtest progress |

## License

Proprietary. All rights reserved.
