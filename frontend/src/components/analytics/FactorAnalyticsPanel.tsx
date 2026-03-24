"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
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
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { formatCurrency, formatNumber, formatPercent } from "@/lib/utils";
import type { FactorAnalytics } from "@/types/backtest";
import { MetricCard } from "./MetricCard";

interface FactorAnalyticsPanelProps {
  backtestId: string;
}

const tooltipStyle = {
  backgroundColor: "hsl(var(--card))",
  border: "1px solid hsl(var(--border))",
  borderRadius: "6px",
  fontSize: "12px",
  color: "hsl(var(--foreground))",
};

export function FactorAnalyticsPanel({ backtestId }: FactorAnalyticsPanelProps) {
  const { data, isLoading, error, refetch } = useQuery<FactorAnalytics>({
    queryKey: ["factor-analytics", backtestId],
    queryFn: () => api.getFactorAnalytics(backtestId),
    enabled: !!backtestId,
  });

  const {
    data: executionData,
    error: executionError,
    refetch: refetchExecution,
  } = useQuery({
    queryKey: ["execution-analytics", backtestId],
    queryFn: () => api.getExecutionAnalytics(backtestId),
    enabled: !!backtestId,
  });

  const analyticsError = error ?? executionError;
  const icSeries = useMemo(
    () =>
      (data?.ic_series ?? []).map((entry, index, series) => {
        const window = series.slice(Math.max(0, index - 19), index + 1);
        const rollingMean = window.reduce((sum, point) => sum + point.ic, 0) / Math.max(window.length, 1);
        return {
          ...entry,
          rolling_ic: rollingMean,
        };
      }),
    [data?.ic_series]
  );
  const lowBreadth = (data?.cross_sectional_breadth ?? 0) < 5;

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        Loading analytics...
      </div>
    );
  }

  if (analyticsError) {
    return (
      <QueryErrorState
        title="Unable to load analytics"
        error={analyticsError}
        onRetry={() => Promise.all([refetch(), refetchExecution()])}
      />
    );
  }

  return (
    <div className="space-y-4">
      {data && (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-6">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs text-muted-foreground">Information Coefficient</CardTitle>
              </CardHeader>
              <CardContent>
                <MetricCard
                  label="Mean IC"
                  value={formatNumber(data.ic_mean ?? 0, 4)}
                  color={(data.ic_mean ?? 0) > 0 ? "green" : "red"}
                  size="sm"
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs text-muted-foreground">IC Information Ratio</CardTitle>
              </CardHeader>
              <CardContent>
                <MetricCard
                  label="ICIR"
                  value={formatNumber(data.icir ?? 0, 4)}
                  color={(data.icir ?? 0) > 0.5 ? "green" : "default"}
                  size="sm"
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs text-muted-foreground">IC Hit Rate</CardTitle>
              </CardHeader>
              <CardContent>
                <MetricCard
                  label="Positive IC"
                  value={formatPercent(data.ic_hit_rate ?? 0)}
                  color={(data.ic_hit_rate ?? 0) >= 0.5 ? "green" : "yellow"}
                  size="sm"
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs text-muted-foreground">Cross-Section Breadth</CardTitle>
              </CardHeader>
              <CardContent>
                <MetricCard
                  label="Median symbols"
                  value={formatNumber(data.cross_sectional_breadth ?? 0, 0)}
                  color={(data.cross_sectional_breadth ?? 0) >= 5 ? "green" : "yellow"}
                  size="sm"
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs text-muted-foreground">Quantile Spread</CardTitle>
              </CardHeader>
              <CardContent>
                <MetricCard
                  label={`Q${Math.max(data.effective_quantiles, 1)} - Q1`}
                  value={formatPercent(data.quantile_spread ?? 0, 3)}
                  color={(data.quantile_spread ?? 0) >= 0 ? "green" : "red"}
                  size="sm"
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs text-muted-foreground">Turnover</CardTitle>
              </CardHeader>
              <CardContent>
                <MetricCard
                  label="Avg turnover"
                  value={formatPercent(data.turnover_rate ?? 0)}
                  size="sm"
                />
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="pb-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-sm">IC Time Series</CardTitle>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Daily cross-sectional IC with a 20-bar rolling mean.
                  </p>
                </div>
                {lowBreadth ? (
                  <Badge variant="warning">
                    Small universe: IC is noisier with {formatNumber(data.cross_sectional_breadth ?? 0, 0)} symbols
                  </Badge>
                ) : (
                  <Badge variant="secondary">Breadth-aware IC view</Badge>
                )}
              </div>
            </CardHeader>
            <CardContent>
              {icSeries.length > 0 ? (
                <ResponsiveContainer width="100%" height={300}>
                  <ComposedChart data={icSeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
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
                      domain={["auto", "auto"]}
                    />
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(value: number, name: string) => [formatNumber(value, 3), name.replace(/_/g, " ")]}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" strokeDasharray="3 3" />
                    <Bar dataKey="ic" name="Daily IC" radius={[2, 2, 0, 0]} maxBarSize={5}>
                      {icSeries.map((entry, index) => (
                        <Cell
                          key={`${entry.date}-${index}`}
                          fill={entry.ic >= 0 ? "rgba(59, 130, 246, 0.75)" : "rgba(239, 68, 68, 0.75)"}
                        />
                      ))}
                    </Bar>
                    <Line
                      type="monotone"
                      dataKey="rolling_ic"
                      name="20-bar rolling mean"
                      stroke="rgba(250, 204, 21, 0.95)"
                      strokeWidth={2}
                      dot={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                  Not enough signal breadth to compute IC.
                </div>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Quantile Returns</CardTitle>
              </CardHeader>
              <CardContent>
                {data.quantile_returns.length > 0 ? (
                  <ResponsiveContainer width="100%" height={260}>
                    <BarChart data={data.quantile_returns} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                      <XAxis
                        dataKey="quantile"
                        tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                        axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                        tickLine={false}
                      />
                      <YAxis
                        tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                        axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                        tickLine={false}
                        tickFormatter={(value: number) => formatPercent(value, 2)}
                      />
                      <Tooltip
                        contentStyle={tooltipStyle}
                        formatter={(value: number, name: string, item) => [
                          formatPercent(value, 3),
                          `${name} (${item?.payload?.count ?? 0} observations)`,
                        ]}
                        labelFormatter={(value: number) => `Quantile ${value}`}
                      />
                      <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" strokeDasharray="3 3" />
                      <Bar dataKey="avg_return" radius={[4, 4, 0, 0]} maxBarSize={40}>
                        {data.quantile_returns.map((entry, index) => (
                          <Cell
                            key={`${entry.quantile}-${index}`}
                            fill={
                              index === data.quantile_returns.length - 1
                                ? "rgba(34, 197, 94, 0.85)"
                                : index === 0
                                  ? "rgba(239, 68, 68, 0.85)"
                                  : "rgba(59, 130, 246, 0.75)"
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                    Not enough varied signals to compute quantile buckets.
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Factor Decay</CardTitle>
              </CardHeader>
              <CardContent>
                {data.factor_decay.length > 0 ? (
                  <ResponsiveContainer width="100%" height={260}>
                    <LineChart data={data.factor_decay} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                      <XAxis
                        dataKey="horizon"
                        tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                        axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                        tickLine={false}
                        label={{ value: "Forward horizon (bars)", position: "insideBottom", offset: -4, fill: "rgba(255,255,255,0.5)" }}
                      />
                      <YAxis
                        tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
                        axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
                        tickLine={false}
                      />
                      <Tooltip
                        contentStyle={tooltipStyle}
                        formatter={(value: number) => [formatNumber(value, 3), "Average IC"]}
                        labelFormatter={(value: number) => `${value} bars`}
                      />
                      <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" strokeDasharray="3 3" />
                      <Line
                        type="monotone"
                        dataKey="ic"
                        stroke="rgba(168, 85, 247, 0.9)"
                        strokeWidth={2}
                        dot={{ r: 3 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                    Not enough observations to measure decay across horizons.
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Cumulative Factor Return</CardTitle>
            </CardHeader>
            <CardContent>
              {data.cumulative_factor_return.length > 0 ? (
                <ResponsiveContainer width="100%" height={260}>
                  <LineChart data={data.cumulative_factor_return} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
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
                      tickFormatter={(value: number) => formatPercent(value, 0)}
                    />
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(value: number) => [formatPercent(value, 2), "Cumulative return"]}
                    />
                    <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" strokeDasharray="3 3" />
                    <Line
                      type="monotone"
                      dataKey="cumulative_return"
                      stroke="rgba(59, 130, 246, 0.95)"
                      strokeWidth={2}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                  No cumulative factor return series available.
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}

      {executionData && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Execution Analytics</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <MetricCard
              label="Avg Slippage (bps)"
              value={formatNumber(executionData.avg_slippage_bps ?? 0)}
              size="sm"
            />
            <MetricCard
              label="Fill Rate"
              value={formatPercent(executionData.fill_rate ?? 0)}
              color={executionData.fill_rate >= 0.95 ? "green" : "yellow"}
              size="sm"
            />
            <MetricCard
              label="Avg Participation"
              value={formatPercent(executionData.volume_participation_rate ?? 0)}
              size="sm"
            />
            <MetricCard
              label="Total Commission"
              value={formatCurrency(executionData.total_commissions ?? 0)}
              size="sm"
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
