"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, Filter, Search, XCircle } from "lucide-react";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { ExplainButton } from "./ExplainButton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useBacktestTraces } from "@/hooks/useBacktest";
import { cn, formatNumber } from "@/lib/utils";
import type { DecisionTrace, GateResult } from "@/types/backtest";
import type { PaginatedResponse } from "@/types/api";

interface DecisionTraceTableProps {
  backtestId: string;
}

const GATE_NAMES = [
  "universe_filter",
  "data_availability",
  "warmup_period",
  "signal_evaluation",
  "signal_threshold",
  "position_limit",
  "portfolio_heat",
  "drawdown_gate",
  "risk_gate",
  "execution_check",
  "order_submitted",
  "fill_result",
];

function GatePill({ gate }: { gate: GateResult }) {
  return (
    <div
      className={cn(
        "flex items-center gap-1 rounded px-1.5 py-0.5 text-xs",
        gate.passed ? "bg-green-500/10 text-green-400" : "bg-red-500/10 text-red-400"
      )}
      title={gate.reason}
    >
      {gate.passed ? <CheckCircle2 className="h-3 w-3 shrink-0" /> : <XCircle className="h-3 w-3 shrink-0" />}
      <span className="truncate">{gate.gate_name.replace(/_/g, " ")}</span>
    </div>
  );
}

function TraceCard({ trace, backtestId }: { trace: DecisionTrace; backtestId: string }) {
  const [expanded, setExpanded] = useState(false);
  const gateMap = useMemo(() => {
    const map: Record<string, GateResult> = {};
    trace.gates.forEach((gate) => {
      map[gate.gate_name] = gate;
    });
    return map;
  }, [trace.gates]);

  return (
    <Card className="overflow-visible">
      <CardContent className="p-0">
        <button
          type="button"
          className="flex w-full flex-col gap-3 p-4 text-left transition-colors hover:bg-muted/25"
          onClick={() => setExpanded((value) => !value)}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold">{trace.symbol}</span>
                <Badge
                  variant="outline"
                  className={cn(
                    "text-xs",
                    trace.action === "long" || trace.action === "buy"
                      ? "bg-green-500/10 text-green-400 border-green-500/20"
                      : trace.action === "short" || trace.action === "sell"
                      ? "bg-red-500/10 text-red-400 border-red-500/20"
                      : "bg-gray-500/10 text-gray-400 border-gray-500/20"
                  )}
                >
                  {trace.action}
                </Badge>
                {trace.trace_type && <Badge variant="secondary" className="text-xs">{trace.trace_type}</Badge>}
              </div>
              <p className="text-xs font-mono text-muted-foreground">
                {trace.timestamp ? trace.timestamp.slice(0, 16).replace("T", " ") : trace.date}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="secondary" className="text-xs">
                {trace.gates_passed} pass / {trace.gates_failed} fail
              </Badge>
              <Badge variant="outline" className="text-xs">
                Close ${formatNumber(trace.bar_close)}
              </Badge>
              {expanded ? <ChevronUp className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            {trace.signal_value != null && (
              <span className="rounded bg-muted/40 px-2 py-1 font-mono">
                Signal {formatNumber(trace.signal_value, 4)}
              </span>
            )}
            {trace.fill_price != null && (
              <span className="rounded bg-muted/40 px-2 py-1 font-mono">
                Fill ${formatNumber(trace.fill_price)}
              </span>
            )}
            {trace.gates.slice(0, 4).map((gate) => (
              <GatePill key={`${trace.trace_id}-${gate.gate_name}`} gate={gate} />
            ))}
          </div>
        </button>

        {expanded && (
          <div className="space-y-4 border-t border-border/50 px-4 py-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">AI Explanation</p>
                <ExplainButton
                  backtestId={backtestId}
                  date={trace.timestamp ? trace.timestamp.slice(0, 10) : trace.date}
                  symbol={trace.symbol}
                  timestamp={trace.timestamp ?? undefined}
                  traceType={trace.trace_type ?? undefined}
                  action={trace.action}
                />
              </div>
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Gate Results</p>
                <div className="grid gap-2 md:grid-cols-2">
                  {GATE_NAMES.map((name) => {
                    const gate = gateMap[name];
                    return gate ? (
                      <GatePill key={`${trace.trace_id}-${name}`} gate={gate} />
                    ) : (
                      <div key={`${trace.trace_id}-${name}`} className="rounded border border-dashed border-border/60 px-2 py-1 text-xs text-muted-foreground">
                        {name.replace(/_/g, " ")}
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Bar Snapshot</p>
                <div className="grid gap-2 sm:grid-cols-2">
                  <div className="rounded-md border border-border/60 bg-muted/10 px-3 py-2 text-xs">
                    <p className="text-muted-foreground">Open</p>
                    <p className="font-mono">${formatNumber(trace.bar_open)}</p>
                  </div>
                  <div className="rounded-md border border-border/60 bg-muted/10 px-3 py-2 text-xs">
                    <p className="text-muted-foreground">High</p>
                    <p className="font-mono">${formatNumber(trace.bar_high)}</p>
                  </div>
                  <div className="rounded-md border border-border/60 bg-muted/10 px-3 py-2 text-xs">
                    <p className="text-muted-foreground">Low</p>
                    <p className="font-mono">${formatNumber(trace.bar_low)}</p>
                  </div>
                  <div className="rounded-md border border-border/60 bg-muted/10 px-3 py-2 text-xs">
                    <p className="text-muted-foreground">Volume</p>
                    <p className="font-mono">{trace.bar_volume.toLocaleString()}</p>
                  </div>
                </div>
              </div>
            </div>

            {Object.keys(trace.indicators).length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Indicators</p>
                <div className="grid gap-2 md:grid-cols-3">
                  {Object.entries(trace.indicators).map(([name, value]) => (
                    <div key={`${trace.trace_id}-${name}`} className="rounded-md border border-border/60 bg-muted/10 px-3 py-2 text-xs">
                      <p className="text-muted-foreground">{name}</p>
                      <p className="font-mono">{formatNumber(value, 4)}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {Object.keys(trace.portfolio_state).length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Portfolio State</p>
                <div className="grid gap-2 md:grid-cols-3">
                  {Object.entries(trace.portfolio_state).map(([name, value]) => (
                    <div key={`${trace.trace_id}-${name}`} className="rounded-md border border-border/60 bg-muted/10 px-3 py-2 text-xs">
                      <p className="text-muted-foreground">{name.replace(/_/g, " ")}</p>
                      <p className="font-mono">{formatNumber(value)}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {trace.metadata && Object.keys(trace.metadata).length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Metadata</p>
                <pre className="overflow-x-auto rounded-md border border-border/60 bg-muted/10 p-3 text-[11px]">
                  {JSON.stringify(trace.metadata, null, 2)}
                </pre>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function DecisionTraceTable({ backtestId }: DecisionTraceTableProps) {
  const [symbolFilter, setSymbolFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [actionFilter, setActionFilter] = useState<string>("");
  const loadMoreRef = useRef<HTMLDivElement | null>(null);

  const filters = useMemo(() => {
    const next: Record<string, string> = {};
    if (symbolFilter) next.symbol = symbolFilter;
    if (dateFilter) next.date_from = dateFilter;
    if (actionFilter) next.action = actionFilter;
    return next;
  }, [actionFilter, dateFilter, symbolFilter]);

  const {
    data,
    isLoading,
    error,
    refetch,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useBacktestTraces(backtestId, filters);

  const pages = ((data as { pages: PaginatedResponse<DecisionTrace>[] } | undefined)?.pages ?? []);
  const traces = useMemo(
    () => pages.flatMap((page) => page.items),
    [pages]
  );
  const total = pages[0]?.total ?? traces.length;

  useEffect(() => {
    const node = loadMoreRef.current;
    if (!node || !hasNextPage) {
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          void fetchNextPage();
        }
      },
      { rootMargin: "500px 0px 500px 0px" }
    );

    observer.observe(node);
    return () => observer.disconnect();
  }, [fetchNextPage, hasNextPage, traces.length]);

  if (error) {
    return (
      <QueryErrorState
        title="Unable to load decision traces"
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

  return (
    <Card className="overflow-visible">
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-sm">
          <Filter className="h-4 w-4" />
          Decision Traces
          <Badge variant="secondary" className="text-xs">
            {total.toLocaleString()} rows
          </Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_180px_160px]">
          <div>
            <Label className="text-xs">Symbol</Label>
            <div className="relative">
              <Search className="absolute left-2 top-2 h-3.5 w-3.5 text-muted-foreground" />
              <Input
                className="h-8 pl-7 text-xs"
                placeholder="Filter by symbol..."
                value={symbolFilter}
                onChange={(event) => setSymbolFilter(event.target.value.toUpperCase())}
              />
            </div>
          </div>
          <div>
            <Label className="text-xs">Date</Label>
            <Input
              type="date"
              className="h-8 text-xs"
              value={dateFilter}
              onChange={(event) => setDateFilter(event.target.value)}
            />
          </div>
          <div>
            <Label className="text-xs">Action</Label>
            <Select value={actionFilter || "all"} onValueChange={(value) => setActionFilter(value === "all" ? "" : value)}>
              <SelectTrigger className="h-8 text-xs">
                <SelectValue placeholder="All" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All</SelectItem>
                <SelectItem value="buy">Buy</SelectItem>
                <SelectItem value="sell">Sell</SelectItem>
                <SelectItem value="block">Block</SelectItem>
                <SelectItem value="hold">Hold</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        {isLoading ? (
          <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
            Loading decision traces...
          </div>
        ) : traces.length === 0 ? (
          <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
            No traces found matching the current filters.
          </div>
        ) : (
          <div className="space-y-3">
            {traces.map((trace: DecisionTrace, index: number) => (
              <TraceCard
                key={trace.trace_id ?? `${trace.timestamp ?? trace.date}-${trace.symbol}-${index}`}
                trace={trace}
                backtestId={backtestId}
              />
            ))}
            <div ref={loadMoreRef} className="h-6" />
            {isFetchingNextPage && (
              <div className="flex items-center justify-center py-4 text-xs text-muted-foreground">
                Loading more traces...
              </div>
            )}
            {!hasNextPage && traces.length > 0 && (
              <div className="flex items-center justify-center py-4 text-xs text-muted-foreground">
                Reached the end of the decision trace stream.
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
