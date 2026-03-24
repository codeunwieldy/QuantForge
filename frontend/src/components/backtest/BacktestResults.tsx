"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { BarChart3, Brain, ChevronLeft, ChevronRight, LineChart, Shield, Table2 } from "lucide-react";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { TearSheetPanel } from "@/components/analytics/TearSheetPanel";
import { FactorAnalyticsPanel } from "@/components/analytics/FactorAnalyticsPanel";
import { IntradayResearchPanel } from "@/components/analytics/IntradayResearchPanel";
import { RobustnessPanel } from "@/components/analytics/RobustnessPanel";
import { DrawdownChart } from "@/components/charts/DrawdownChart";
import { EquityCurveChart } from "@/components/charts/EquityCurveChart";
import { ReturnDistribution } from "@/components/charts/ReturnDistribution";
import { TradeScatterPlot } from "@/components/charts/TradeScatterPlot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useBacktestResults, useBacktestTrades, useIntradayResearch } from "@/hooks/useBacktest";
import { cn, formatCurrency, formatNumber, formatPercent } from "@/lib/utils";
import type { Backtest, TradeRecord } from "@/types/backtest";
import { DecisionTraceTable } from "./DecisionTraceTable";

interface BacktestResultsProps {
  backtest: Backtest;
}

function formatParameterValue(value: unknown) {
  if (typeof value === "number") {
    return Number.isInteger(value) ? value.toString() : value.toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
  }
  if (typeof value === "boolean") {
    return value ? "true" : "false";
  }
  if (value == null) {
    return "null";
  }
  return String(value);
}

function formatHoldDuration(trade: TradeRecord) {
  if (trade.hold_minutes == null) {
    return `${trade.hold_period}d`;
  }
  if (trade.hold_minutes < 60) {
    return `${trade.hold_minutes}m`;
  }
  const hours = Math.floor(trade.hold_minutes / 60);
  const minutes = trade.hold_minutes % 60;
  return minutes > 0 ? `${hours}h ${minutes}m` : `${hours}h`;
}

function TradesTable({ backtestId }: { backtestId: string }) {
  const router = useRouter();
  const [page, setPage] = useState(1);
  const { data, isLoading, error, refetch } = useBacktestTrades(backtestId, page);
  const trades: TradeRecord[] = data?.items ?? [];
  const totalPages = data?.total_pages ?? 1;

  if (error) {
    return (
      <QueryErrorState
        title="Unable to load trades"
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="overflow-hidden rounded-lg border">
        <ScrollArea className="max-h-[500px]">
          <table className="w-full">
            <thead className="sticky top-0 bg-muted/50">
              <tr>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Symbol</th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Entry</th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Exit</th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Action</th>
                <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Reason</th>
                <th className="px-3 py-2 text-right text-xs font-medium text-muted-foreground">Qty</th>
                <th className="px-3 py-2 text-right text-xs font-medium text-muted-foreground">Entry $</th>
                <th className="px-3 py-2 text-right text-xs font-medium text-muted-foreground">Exit $</th>
                <th className="px-3 py-2 text-right text-xs font-medium text-muted-foreground">PnL</th>
                <th className="px-3 py-2 text-right text-xs font-medium text-muted-foreground">PnL %</th>
                <th className="px-3 py-2 text-right text-xs font-medium text-muted-foreground">Hold</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr>
                  <td colSpan={11} className="px-3 py-8 text-center text-sm text-muted-foreground">
                    Loading trades...
                  </td>
                </tr>
              ) : trades.length === 0 ? (
                <tr>
                  <td colSpan={11} className="px-3 py-8 text-center text-sm text-muted-foreground">
                    No trades found.
                  </td>
                </tr>
              ) : (
                trades.map((trade, index) => (
                  <tr
                    key={trade.trade_id ?? index}
                    className="border-b border-border/50 transition-colors hover:bg-muted/30 cursor-pointer"
                    onClick={() => router.push(`/backtests/${backtestId}/trades/${trade.trade_id}`)}
                  >
                    <td className="px-3 py-2 text-xs font-semibold">{trade.symbol}</td>
                    <td className="px-3 py-2 text-xs font-mono">{trade.entry_timestamp?.slice(0, 16).replace("T", " ") ?? trade.entry_date}</td>
                    <td className="px-3 py-2 text-xs font-mono">{trade.exit_timestamp?.slice(0, 16).replace("T", " ") ?? trade.exit_date}</td>
                    <td className="px-3 py-2 text-xs">
                      <Badge
                        variant="outline"
                        className={cn(
                          "text-xs",
                          trade.action === "long"
                            ? "border-green-500/20 bg-green-500/10 text-green-400"
                            : "border-red-500/20 bg-red-500/10 text-red-400"
                        )}
                      >
                        {trade.action}
                      </Badge>
                    </td>
                    <td className="px-3 py-2 text-xs text-muted-foreground">{trade.exit_reason ?? "n/a"}</td>
                    <td className="px-3 py-2 text-right text-xs font-mono">{trade.quantity}</td>
                    <td className="px-3 py-2 text-right text-xs font-mono">${formatNumber(trade.entry_price)}</td>
                    <td className="px-3 py-2 text-right text-xs font-mono">${formatNumber(trade.exit_price)}</td>
                    <td className={cn("px-3 py-2 text-right text-xs font-mono font-semibold", trade.pnl >= 0 ? "text-green-400" : "text-red-400")}>
                      {trade.pnl >= 0 ? "+" : ""}
                      {formatCurrency(trade.pnl)}
                    </td>
                    <td className={cn("px-3 py-2 text-right text-xs font-mono", trade.pnl_pct >= 0 ? "text-green-400" : "text-red-400")}>
                      {formatPercent(trade.pnl_pct)}
                    </td>
                    <td className="px-3 py-2 text-right text-xs font-mono">{formatHoldDuration(trade)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </ScrollArea>
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-between">
          <p className="text-xs text-muted-foreground">
            Page {page} of {totalPages}
          </p>
          <div className="flex gap-1">
            <Button
              variant="outline"
              size="icon"
              className="h-7 w-7"
              disabled={page <= 1}
              onClick={() => setPage((current) => Math.max(1, current - 1))}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <Button
              variant="outline"
              size="icon"
              className="h-7 w-7"
              disabled={page >= totalPages}
              onClick={() => setPage((current) => current + 1)}
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

export function BacktestResultsView({ backtest }: BacktestResultsProps) {
  const { data: results, isLoading, error, refetch } = useBacktestResults(backtest.id);
  const intradayResearchQuery = useIntradayResearch(backtest.id, !!results && !results.metrics.intraday_research);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        Loading backtest results...
      </div>
    );
  }

  if (error) {
    return (
      <QueryErrorState
        title="Unable to load backtest results"
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

  if (!results) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        No results available for this backtest.
      </div>
    );
  }

  const intradayResearch = results.metrics.intraday_research ?? intradayResearchQuery.data;
  const parameterChanges = results.metrics.strategy_parameter_changes ?? [];
  const parameterEntries = Object.entries(results.metrics.strategy_parameters ?? {});

  return (
    <Tabs defaultValue="overview" className="space-y-4">
      <TabsList>
        <TabsTrigger value="overview" className="text-xs">
          <BarChart3 className="mr-1 h-3.5 w-3.5" />
          Overview
        </TabsTrigger>
        <TabsTrigger value="trades" className="text-xs">
          <Table2 className="mr-1 h-3.5 w-3.5" />
          Trades
        </TabsTrigger>
        {intradayResearch && (
          <TabsTrigger value="research" className="text-xs">
            <Brain className="mr-1 h-3.5 w-3.5" />
            Research
          </TabsTrigger>
        )}
        <TabsTrigger value="traces" className="text-xs">
          <Brain className="mr-1 h-3.5 w-3.5" />
          Decision Traces
        </TabsTrigger>
        <TabsTrigger value="analytics" className="text-xs">
          <LineChart className="mr-1 h-3.5 w-3.5" />
          Analytics
        </TabsTrigger>
        <TabsTrigger value="robustness" className="text-xs">
          <Shield className="mr-1 h-3.5 w-3.5" />
          Robustness
        </TabsTrigger>
      </TabsList>

      <TabsContent value="overview" className="space-y-4">
        {(parameterChanges.length > 0 || parameterEntries.length > 0) && (
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Strategy Parameters</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                {results.metrics.strategy_class_name && (
                  <Badge variant="outline">{results.metrics.strategy_class_name}</Badge>
                )}
                {results.metrics.strategy_parameter_baseline_class && (
                  <Badge variant="secondary">
                    Baseline {results.metrics.strategy_parameter_baseline_class}
                  </Badge>
                )}
              </div>

              {parameterChanges.length > 0 ? (
                <div className="space-y-2">
                  <p className="text-xs font-medium text-muted-foreground">Changed From Baseline</p>
                  <div className="flex flex-wrap gap-2">
                    {parameterChanges.map((change) => (
                      <Badge key={change.name} variant="secondary" className="font-mono text-[11px]">
                        {change.name}: {formatParameterValue(change.default)} {"->"} {formatParameterValue(change.current)}
                      </Badge>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">
                  This run used the baseline strategy parameters without overrides.
                </p>
              )}

              {parameterEntries.length > 0 && (
                <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
                  {parameterEntries.map(([name, value]) => (
                    <div key={name} className="rounded-md border border-border/60 bg-muted/15 px-3 py-2">
                      <p className="text-[11px] uppercase tracking-wide text-muted-foreground">{name}</p>
                      <p className="font-mono text-sm">{formatParameterValue(value)}</p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        )}

        <TearSheetPanel metrics={results.metrics} />

        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Equity Curve</CardTitle>
            </CardHeader>
            <CardContent>
              <EquityCurveChart data={results.equity_curve} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Drawdown</CardTitle>
            </CardHeader>
            <CardContent>
              <DrawdownChart data={results.drawdown_series} />
            </CardContent>
          </Card>
        </div>

        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Return Distribution</CardTitle>
            </CardHeader>
            <CardContent>
              <ReturnDistribution equityCurve={results.equity_curve} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Trade PnL Scatter</CardTitle>
            </CardHeader>
            <CardContent>
              <TradeScatterPlot backtestId={backtest.id} />
            </CardContent>
          </Card>
        </div>
      </TabsContent>

      <TabsContent value="trades">
        <TradesTable backtestId={backtest.id} />
      </TabsContent>

      {intradayResearch && (
        <TabsContent value="research">
          <IntradayResearchPanel research={intradayResearch} />
        </TabsContent>
      )}

      <TabsContent value="traces">
        <DecisionTraceTable backtestId={backtest.id} />
      </TabsContent>

      <TabsContent value="analytics">
        <FactorAnalyticsPanel backtestId={backtest.id} />
      </TabsContent>

      <TabsContent value="robustness">
        <RobustnessPanel backtestId={backtest.id} />
      </TabsContent>
    </Tabs>
  );
}
