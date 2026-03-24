"use client";

import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { MetricCard } from "@/components/analytics/MetricCard";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useRobustness } from "@/hooks/useBacktest";
import { cn, formatCurrency, formatNumber, formatPercent } from "@/lib/utils";

interface RobustnessPanelProps {
  backtestId: string;
}

interface HistogramBin {
  binStart: number;
  binEnd: number;
  label: string;
  count: number;
}

const tooltipStyle = {
  backgroundColor: "hsl(var(--card))",
  border: "1px solid hsl(var(--border))",
  borderRadius: "6px",
  fontSize: "12px",
  color: "hsl(var(--foreground))",
};

function buildHistogram(values: number[], bins = 24): HistogramBin[] {
  if (values.length === 0) {
    return [];
  }

  const min = Math.min(...values);
  const max = Math.max(...values);
  const safeBins = Math.max(1, bins);
  const range = max - min;

  if (range === 0) {
    return [{ binStart: min, binEnd: max, label: `${min.toFixed(3)}`, count: values.length }];
  }

  const binWidth = range / safeBins;
  const histogram: HistogramBin[] = [];

  for (let index = 0; index < safeBins; index += 1) {
    const binStart = min + index * binWidth;
    const binEnd = index === safeBins - 1 ? max : binStart + binWidth;
    const count = values.filter((value) =>
      index === safeBins - 1
        ? value >= binStart && value <= binEnd
        : value >= binStart && value < binEnd
    ).length;

    histogram.push({
      binStart,
      binEnd,
      label: `${binStart.toFixed(3)} to ${binEnd.toFixed(3)}`,
      count,
    });
  }

  return histogram;
}

function percentile(values: number[], fraction: number): number | null {
  if (values.length === 0) {
    return null;
  }

  const sorted = [...values].sort((left, right) => left - right);
  const index = Math.min(sorted.length - 1, Math.max(0, Math.round((sorted.length - 1) * fraction)));
  return sorted[index] ?? null;
}

export function RobustnessPanel({ backtestId }: RobustnessPanelProps) {
  const { data, isLoading, error, refetch } = useRobustness(backtestId);
  const [monteCarloView, setMonteCarloView] = useState<"fan" | "envelope">("fan");
  const [visiblePathCount, setVisiblePathCount] = useState(12);

  const monteCarloHistogram = useMemo(
    () => buildHistogram(data?.monte_carlo_sharpe_distribution ?? []),
    [data?.monte_carlo_sharpe_distribution]
  );
  const blockBootstrapHistogram = useMemo(
    () => buildHistogram(data?.block_bootstrap_sharpe_distribution ?? []),
    [data?.block_bootstrap_sharpe_distribution]
  );
  const monteCarloPercentiles = useMemo(() => {
    const distribution = data?.monte_carlo_sharpe_distribution ?? [];
    return {
      p05: percentile(distribution, 0.05),
      median: percentile(distribution, 0.5),
      p95: percentile(distribution, 0.95),
    };
  }, [data?.monte_carlo_sharpe_distribution]);
  const terminalReturnHistogram = useMemo(() => {
    if (!data?.monte_carlo_terminal_values?.length || !data.monte_carlo_equity_bands.length) {
      return [];
    }

    const initialEquity = data.monte_carlo_equity_bands[0]?.observed_equity ?? 1;
    const terminalReturns = data.monte_carlo_terminal_values.map((value) => (value / initialEquity) - 1);
    return buildHistogram(terminalReturns);
  }, [data?.monte_carlo_equity_bands, data?.monte_carlo_terminal_values]);
  const sampleKeys = useMemo(() => {
    const firstRow = data?.monte_carlo_sample_paths?.[0];
    if (!firstRow) {
      return [];
    }
    return Object.keys(firstRow).filter((key) => key.startsWith("path_"));
  }, [data?.monte_carlo_sample_paths]);
  const fanSeries = useMemo(() => {
    if (!data?.monte_carlo_equity_bands?.length || !data.monte_carlo_sample_paths?.length) {
      return [];
    }

    const initialEquity = data.monte_carlo_equity_bands[0]?.observed_equity ?? 1;
    return data.monte_carlo_sample_paths.map((point, index) => {
      const bandPoint = data.monte_carlo_equity_bands[index];
      const row: Record<string, number | string> = {
        date: point.date,
        observed_return: (bandPoint.observed_equity / initialEquity) - 1,
        ci_5_return: (bandPoint.ci_5 / initialEquity) - 1,
        ci_50_return: (bandPoint.ci_50 / initialEquity) - 1,
        ci_95_return: (bandPoint.ci_95 / initialEquity) - 1,
      };

      sampleKeys.forEach((key) => {
        const value = point[key as keyof typeof point];
        if (typeof value === "number") {
          row[key] = (value / initialEquity) - 1;
        }
      });

      return row;
    });
  }, [data?.monte_carlo_equity_bands, data?.monte_carlo_sample_paths, sampleKeys]);
  const visibleSampleKeys = sampleKeys.slice(0, visiblePathCount);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        Computing robustness metrics...
      </div>
    );
  }

  if (error) {
    return (
      <QueryErrorState
        title="Unable to load robustness analysis"
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

  if (!data) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        No robustness data available.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Deflated Sharpe Ratio</CardTitle>
          </CardHeader>
          <CardContent>
            <MetricCard
              label="DSR"
              value={formatNumber(data.deflated_sharpe_ratio ?? 0)}
              color={(data.deflated_sharpe_ratio ?? 0) > 1.96 ? "green" : "yellow"}
              subtitle={`p=${formatNumber(data.dsr_pvalue ?? 1, 4)}`}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Monte Carlo</CardTitle>
          </CardHeader>
          <CardContent>
            <MetricCard
              label="Sharpe <= 0"
              value={formatPercent(data.monte_carlo_probability_negative_sharpe ?? 0)}
              color={(data.monte_carlo_probability_negative_sharpe ?? 1) < 0.25 ? "green" : "yellow"}
              subtitle={`Observed Sharpe ${formatNumber(data.monte_carlo_observed_sharpe ?? 0)} | Terminal loss ${formatPercent(data.monte_carlo_probability_terminal_loss ?? 0)}`}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Walk-Forward</CardTitle>
          </CardHeader>
          <CardContent>
            <MetricCard
              label="Average OOS Sharpe"
              value={formatNumber(data.walk_forward_oos_sharpe ?? 0)}
              color={(data.walk_forward_oos_sharpe ?? 0) > 0 ? "green" : "red"}
              subtitle={`${data.walk_forward_results.length} folds`}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">PBO</CardTitle>
          </CardHeader>
          <CardContent>
            <MetricCard
              label="Overfitting risk"
              value={formatPercent(data.pbo_probability ?? 0)}
              color={(data.pbo_probability ?? 0.5) < 0.5 ? "green" : "red"}
              subtitle="Single backtests have limited CSCV context."
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Terminal Value Range</CardTitle>
          </CardHeader>
          <CardContent>
            <MetricCard
              label="5-95%"
              value={
                data.monte_carlo_terminal_value_ci_5 != null && data.monte_carlo_terminal_value_ci_95 != null
                  ? `${formatCurrency(data.monte_carlo_terminal_value_ci_5)} to ${formatCurrency(data.monte_carlo_terminal_value_ci_95)}`
                  : "N/A"
              }
              subtitle="Block bootstrap preserves short-term dependence."
            />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="text-sm">Monte Carlo Simulation Paths</CardTitle>
              <p className="mt-1 text-xs text-muted-foreground">
                Interactive fan view of simulated return paths, plus the 5th, median, and 95th percentile envelope.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="info">{sampleKeys.length} sampled paths loaded</Badge>
              <div className="flex items-center gap-1 rounded-md border border-border/70 p-1">
                <Button
                  type="button"
                  size="sm"
                  variant={monteCarloView === "fan" ? "default" : "ghost"}
                  className="h-7 px-2 text-xs"
                  onClick={() => setMonteCarloView("fan")}
                >
                  Path fan
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={monteCarloView === "envelope" ? "default" : "ghost"}
                  className="h-7 px-2 text-xs"
                  onClick={() => setMonteCarloView("envelope")}
                >
                  Envelope
                </Button>
              </div>
              <div className="flex items-center gap-1 rounded-md border border-border/70 p-1">
                {[12, 24].map((count) => (
                  <Button
                    key={count}
                    type="button"
                    size="sm"
                    variant={visiblePathCount === count ? "default" : "ghost"}
                    className="h-7 px-2 text-xs"
                    onClick={() => setVisiblePathCount(count)}
                  >
                    {count} paths
                  </Button>
                ))}
              </div>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {fanSeries.length > 0 ? (
            <ResponsiveContainer width="100%" height={340}>
              {monteCarloView === "fan" ? (
                <LineChart data={fanSeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                    interval="preserveStartEnd"
                  />
                  <YAxis
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                    tickFormatter={(value: number) => formatPercent(value, 1)}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    content={<MonteCarloTooltip />}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" strokeDasharray="3 3" />
                  {visibleSampleKeys.map((key) => (
                    <Line
                      key={key}
                      type="monotone"
                      dataKey={key}
                      stroke="rgba(59, 130, 246, 0.15)"
                      strokeWidth={1}
                      dot={false}
                      activeDot={false}
                      legendType="none"
                    />
                  ))}
                  <Line
                    type="monotone"
                    dataKey="ci_50_return"
                    name="Median simulated"
                    stroke="rgba(59, 130, 246, 0.95)"
                    strokeWidth={2}
                    dot={false}
                    strokeDasharray="4 3"
                  />
                  <Line
                    type="monotone"
                    dataKey="observed_return"
                    name="Observed"
                    stroke="rgba(34, 197, 94, 0.95)"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              ) : (
                <AreaChart data={fanSeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                    interval="preserveStartEnd"
                  />
                  <YAxis
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                    tickFormatter={(value: number) => formatPercent(value, 1)}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    content={<MonteCarloTooltip />}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" strokeDasharray="3 3" />
                  <Area dataKey="ci_5_return" stackId="band" stroke="transparent" fill="transparent" />
                  <Area
                    dataKey={(entry: Record<string, number>) => (entry.ci_95_return ?? 0) - (entry.ci_5_return ?? 0)}
                    name="5-95% band"
                    stackId="band"
                    stroke="transparent"
                    fill="rgba(59, 130, 246, 0.14)"
                  />
                  <Line
                    type="monotone"
                    dataKey="observed_return"
                    name="Observed"
                    stroke="rgba(34, 197, 94, 0.95)"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="ci_50_return"
                    name="Median simulated"
                    stroke="rgba(59, 130, 246, 0.95)"
                    strokeWidth={2}
                    dot={false}
                    strokeDasharray="4 3"
                  />
                  <Line
                    type="monotone"
                    dataKey="ci_95_return"
                    name="95th percentile"
                    stroke="rgba(59, 130, 246, 0.45)"
                    strokeWidth={1}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="ci_5_return"
                    name="5th percentile"
                    stroke="rgba(59, 130, 246, 0.45)"
                    strokeWidth={1}
                    dot={false}
                  />
                </AreaChart>
              )}
            </ResponsiveContainer>
          ) : (
            <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
              Not enough history to build the Monte Carlo simulation view.
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Monte Carlo Sharpe Distribution</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <MetricCard label="5th percentile" value={formatNumber(monteCarloPercentiles.p05 ?? 0)} size="sm" />
              <MetricCard label="Median" value={formatNumber(monteCarloPercentiles.median ?? 0)} size="sm" />
              <MetricCard label="95th percentile" value={formatNumber(monteCarloPercentiles.p95 ?? 0)} size="sm" />
            </div>
            {monteCarloHistogram.length > 0 ? (
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={monteCarloHistogram} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                    interval={3}
                  />
                  <YAxis
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    labelFormatter={(value: string) => `Sharpe bin ${value}`}
                    formatter={(value: number) => [value, "Simulations"]}
                  />
                  <Bar dataKey="count" radius={[3, 3, 0, 0]}>
                    {monteCarloHistogram.map((bin, index) => (
                      <Cell
                        key={`${bin.label}-${index}`}
                        fill={
                          (data.monte_carlo_observed_sharpe ?? 0) >= bin.binStart &&
                          (data.monte_carlo_observed_sharpe ?? 0) <= bin.binEnd
                            ? "rgba(34, 197, 94, 0.9)"
                            : "rgba(59, 130, 246, 0.7)"
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                Not enough returns to estimate the Sharpe distribution.
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Terminal Return Distribution</CardTitle>
          </CardHeader>
          <CardContent>
            {terminalReturnHistogram.length > 0 ? (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={terminalReturnHistogram} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                    interval={3}
                  />
                  <YAxis
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    labelFormatter={(value: string) => `Terminal return ${value}`}
                    formatter={(value: number) => [value, "Simulations"]}
                  />
                  <Bar dataKey="count" fill="rgba(34, 197, 94, 0.7)" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                Terminal-value distribution is unavailable for this run.
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Walk-Forward Split Comparison</CardTitle>
          </CardHeader>
          <CardContent>
            {data.walk_forward_results.length > 0 ? (
              <ResponsiveContainer width="100%" height={320}>
                <ComposedChart data={data.walk_forward_results} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                  <XAxis
                    dataKey="split"
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(value: number, name: string) => [formatNumber(value), name.replace(/_/g, " ")]}
                    labelFormatter={(value) => `Fold ${value}`}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" strokeDasharray="3 3" />
                  <Bar dataKey="is_sharpe" name="IS Sharpe" fill="rgba(59, 130, 246, 0.75)" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="oos_sharpe" name="OOS Sharpe" fill="rgba(34, 197, 94, 0.75)" radius={[3, 3, 0, 0]} />
                  <Line type="monotone" dataKey="degradation" name="Degradation" stroke="rgba(250, 204, 21, 0.95)" strokeWidth={2} dot={{ r: 3 }} />
                </ComposedChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                Not enough observations to compute walk-forward splits.
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Block Bootstrap Distribution</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <MetricCard label="5th percentile" value={formatNumber(data.block_bootstrap_ci_5 ?? 0)} size="sm" />
              <MetricCard label="Median" value={formatNumber(data.block_bootstrap_ci_50 ?? 0)} size="sm" />
              <MetricCard label="95th percentile" value={formatNumber(data.block_bootstrap_ci_95 ?? 0)} size="sm" />
            </div>
            {blockBootstrapHistogram.length > 0 ? (
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={blockBootstrapHistogram} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                    interval={3}
                  />
                  <YAxis
                    tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                    axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    labelFormatter={(value: string) => `Sharpe bin ${value}`}
                    formatter={(value: number) => [value, "Simulations"]}
                  />
                  <Bar dataKey="count" fill="rgba(168, 85, 247, 0.65)" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                Not enough returns for block bootstrap.
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Stress Scenarios</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 xl:grid-cols-2">
          {(data.stress_test_results ?? []).map((scenario) => (
            <div key={scenario.scenario} className="rounded-lg border border-border/60 bg-muted/10 p-3">
              <div className="flex items-center justify-between gap-2">
                <p className="text-sm font-medium">{scenario.scenario}</p>
                <Badge
                  variant={scenario.sharpe_ratio >= 0 ? "secondary" : "warning"}
                  className={cn(scenario.sharpe_ratio < 0 && "text-yellow-300")}
                >
                  Sharpe {formatNumber(scenario.sharpe_ratio)}
                </Badge>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-3">
                <MetricCard
                  label="Total return"
                  value={formatPercent(scenario.total_return)}
                  size="sm"
                  color={scenario.total_return >= 0 ? "green" : "red"}
                />
                <MetricCard
                  label="Max drawdown"
                  value={formatPercent(scenario.max_drawdown)}
                  size="sm"
                  color={scenario.max_drawdown >= -0.15 ? "green" : "red"}
                />
                <MetricCard label="Volatility" value={formatPercent(scenario.volatility)} size="sm" />
                <MetricCard
                  label="Sharpe"
                  value={formatNumber(scenario.sharpe_ratio)}
                  size="sm"
                  color={scenario.sharpe_ratio >= 0 ? "green" : "red"}
                />
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

function MonteCarloTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) {
    return null;
  }

  const findValue = (dataKey: string) => {
    const entry = payload.find((item: any) => item.dataKey === dataKey);
    return typeof entry?.value === "number" ? entry.value : null;
  };

  const observed = findValue("observed_return");
  const median = findValue("ci_50_return");
  const p05 = findValue("ci_5_return");
  const p95 = findValue("ci_95_return");

  return (
    <div style={tooltipStyle} className="space-y-1 p-2">
      <p className="font-medium">{label}</p>
      {observed != null && <p>Observed: {formatPercent(observed, 2)}</p>}
      {median != null && <p>Median simulated: {formatPercent(median, 2)}</p>}
      {p05 != null && p95 != null && <p>5-95% band: {formatPercent(p05, 2)} to {formatPercent(p95, 2)}</p>}
    </div>
  );
}
