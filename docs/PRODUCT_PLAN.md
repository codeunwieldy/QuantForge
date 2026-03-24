# Product Improvement Plan

## Priority 1: Strategy Import Workflow

Current state:
- Strategy authoring is still centered on direct editing in Monaco.
- Local file import exists, but the workflow stops at loading raw source into the editor.

Next steps:
- Add a staged import wizard for local files, zip bundles, and git repositories.
- Capture dependency metadata, parameter schemas, and strategy version notes at import time.
- Run preflight compile checks before saving.
- Persist import artifacts so a strategy version is reproducible and reviewable later.

## Priority 2: Analytics Lab

Current state:
- Robustness views are now visual and interactive.
- Experiments still rely on simple forms and raw result output.

Next steps:
- Turn experiments into a saved research workspace with named runs and history.
- Add heatmaps for parameter sweeps and stability surfaces for sensitivity analysis.
- Add backtest comparison views across multiple runs.
- Add rolling metrics by regime, benchmark-relative attribution, and turnover/capacity diagnostics.

## Priority 3: Data Operations

Current state:
- Data pages are mostly read-only.

Next steps:
- Add ingestion jobs and upload flows for new market data.
- Add symbol mapping and snapshot lineage views.
- Add missing-bar, split, dividend, and corporate-action diagnostics.
- Surface data quality warnings before users launch backtests.

## Priority 4: Information Architecture

Current state:
- Strategy and backtest lists rely on client-side filtering over the current page.

Next steps:
- Move to server-side search, filter, and sort.
- Add saved views and pinned strategies/backtests.
- Add compare sets and quick links from dashboard to experiments and diagnostics.
- Promote the most important health and evaluation signals higher in the dashboard.
