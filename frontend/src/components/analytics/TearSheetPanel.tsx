"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MetricCard } from "./MetricCard";
import { formatPercent, formatNumber, formatCurrency } from "@/lib/utils";
import type { TearSheet } from "@/types/backtest";

interface TearSheetPanelProps {
  metrics: TearSheet;
}

interface MonthlyHeatmapRow {
  year: number;
  months: Map<number, number>;
}

export function TearSheetPanel({ metrics }: TearSheetPanelProps) {
  const monthlyHeatmap = buildMonthlyHeatmap(metrics.monthly_returns);

  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-xs text-muted-foreground">Returns</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-3">
          <MetricCard
            label="Total Return"
            value={formatPercent(metrics.total_return)}
            color={metrics.total_return >= 0 ? "green" : "red"}
            size="sm"
          />
          <MetricCard
            label="CAGR"
            value={formatPercent(metrics.cagr)}
            color={metrics.cagr >= 0 ? "green" : "red"}
            size="sm"
          />
          <MetricCard
            label="Volatility"
            value={formatPercent(metrics.annualized_volatility)}
            size="sm"
          />
          <MetricCard
            label="Skewness"
            value={formatNumber(metrics.skewness)}
            size="sm"
          />
          <MetricCard
            label="Kurtosis"
            value={formatNumber(metrics.kurtosis)}
            size="sm"
          />
          <MetricCard
            label="Tail Ratio"
            value={formatNumber(metrics.tail_ratio)}
            size="sm"
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-xs text-muted-foreground">Risk-Adjusted</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-3">
          <MetricCard
            label="Sharpe Ratio"
            value={formatNumber(metrics.sharpe_ratio)}
            color={metrics.sharpe_ratio >= 1 ? "green" : metrics.sharpe_ratio >= 0 ? "yellow" : "red"}
            size="sm"
          />
          <MetricCard
            label="Sortino Ratio"
            value={formatNumber(metrics.sortino_ratio)}
            color={metrics.sortino_ratio >= 1 ? "green" : "default"}
            size="sm"
          />
          <MetricCard
            label="Calmar Ratio"
            value={formatNumber(metrics.calmar_ratio)}
            size="sm"
          />
          <MetricCard
            label="Info Ratio"
            value={metrics.information_ratio != null ? formatNumber(metrics.information_ratio) : "N/A"}
            size="sm"
          />
          <MetricCard
            label="Alpha"
            value={metrics.alpha != null ? formatPercent(metrics.alpha) : "N/A"}
            color={metrics.alpha != null && metrics.alpha > 0 ? "green" : "default"}
            size="sm"
          />
          <MetricCard
            label="Beta"
            value={metrics.beta != null ? formatNumber(metrics.beta) : "N/A"}
            size="sm"
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-xs text-muted-foreground">Drawdown & Risk</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-3">
          <MetricCard
            label="Max Drawdown"
            value={formatPercent(metrics.max_drawdown)}
            color="red"
            size="sm"
          />
          <MetricCard
            label="Max DD Duration"
            value={`${metrics.max_drawdown_duration_days}d`}
            size="sm"
          />
          <MetricCard
            label="Avg Drawdown"
            value={formatPercent(metrics.average_drawdown)}
            color="red"
            size="sm"
          />
          <MetricCard
            label="Recovery"
            value={metrics.max_drawdown_recovery_days != null ? `${metrics.max_drawdown_recovery_days}d` : "Not recovered"}
            size="sm"
          />
          <MetricCard
            label="VaR (95%)"
            value={formatPercent(metrics.var_95)}
            color="red"
            size="sm"
          />
          <MetricCard
            label="CVaR (95%)"
            value={formatPercent(metrics.cvar_95)}
            color="red"
            size="sm"
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-xs text-muted-foreground">Trading</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-3">
          <MetricCard
            label="Total Trades"
            value={metrics.total_trades.toString()}
            size="sm"
          />
          <MetricCard
            label="Win Rate"
            value={formatPercent(metrics.win_rate)}
            color={metrics.win_rate >= 0.5 ? "green" : "yellow"}
            size="sm"
          />
          <MetricCard
            label="Avg Win"
            value={formatPercent(metrics.avg_win)}
            color="green"
            size="sm"
          />
          <MetricCard
            label="Avg Loss"
            value={formatPercent(metrics.avg_loss)}
            color="red"
            size="sm"
          />
          <MetricCard
            label="Profit Factor"
            value={formatNumber(metrics.profit_factor)}
            color={metrics.profit_factor >= 1.5 ? "green" : metrics.profit_factor >= 1 ? "yellow" : "red"}
            size="sm"
          />
          <MetricCard
            label="Expectancy"
            value={formatPercent(metrics.expectancy)}
            color={metrics.expectancy > 0 ? "green" : "red"}
            size="sm"
          />
          <MetricCard
            label="Payoff Ratio"
            value={formatNumber(metrics.payoff_ratio)}
            size="sm"
          />
          <MetricCard
            label="Max Losing Streak"
            value={metrics.longest_losing_streak.toString()}
            color="red"
            size="sm"
          />
        </CardContent>
      </Card>

      {metrics.monthly_returns && metrics.monthly_returns.length > 0 && (
        <Card className="md:col-span-2 xl:col-span-4">
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Monthly Returns</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label="Positive months"
                value={`${monthlyHeatmap.positiveMonths}/${monthlyHeatmap.totalMonths}`}
                color={monthlyHeatmap.positiveMonths >= Math.ceil(monthlyHeatmap.totalMonths / 2) ? "green" : "yellow"}
                size="sm"
              />
              <MetricCard
                label="Average month"
                value={formatPercent(monthlyHeatmap.averageMonthReturn, 2)}
                color={monthlyHeatmap.averageMonthReturn >= 0 ? "green" : "red"}
                size="sm"
              />
              <MetricCard
                label="Best month"
                value={monthlyHeatmap.bestMonth ? formatPercent(monthlyHeatmap.bestMonth.return, 2) : "N/A"}
                subtitle={monthlyHeatmap.bestMonth?.period}
                color="green"
                size="sm"
              />
              <MetricCard
                label="Worst month"
                value={monthlyHeatmap.worstMonth ? formatPercent(monthlyHeatmap.worstMonth.return, 2) : "N/A"}
                subtitle={monthlyHeatmap.worstMonth?.period}
                color="red"
                size="sm"
              />
            </div>

            <div className="space-y-1">
              <div className="grid grid-cols-[72px_repeat(12,minmax(0,1fr))] gap-1">
                <div />
                {["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].map((monthLabel) => (
                  <div key={monthLabel} className="py-1 text-center text-[11px] font-medium text-muted-foreground">
                    {monthLabel}
                  </div>
                ))}
              </div>

              {monthlyHeatmap.rows.map((row) => (
                <div key={row.year} className="grid grid-cols-[72px_repeat(12,minmax(0,1fr))] gap-1">
                  <div className="flex items-center px-2 text-xs font-medium text-muted-foreground">
                    {row.year}
                  </div>
                  {Array.from({ length: 12 }, (_, index) => index + 1).map((month) => {
                    const monthlyReturn = row.months.get(month);
                    if (monthlyReturn == null) {
                      return <div key={month} className="h-10 rounded-md border border-border/40 bg-muted/20" />;
                    }

                    const relativeIntensity = monthlyHeatmap.maxAbsReturn > 0
                      ? Math.abs(monthlyReturn) / monthlyHeatmap.maxAbsReturn
                      : 0;
                    const backgroundColor = monthlyReturn >= 0
                      ? `rgba(34, 197, 94, ${0.18 + relativeIntensity * 0.62})`
                      : `rgba(239, 68, 68, ${0.18 + relativeIntensity * 0.62})`;

                    return (
                      <div
                        key={month}
                        className="flex h-10 items-center justify-center rounded-md border border-border/30 text-[11px] font-mono"
                        style={{ backgroundColor }}
                        title={`${row.year}-${String(month).padStart(2, "0")}: ${formatPercent(monthlyReturn, 2)}`}
                      >
                        {(monthlyReturn * 100).toFixed(1)}
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function buildMonthlyHeatmap(monthlyReturns: Array<{ period: string; return: number }>) {
  const yearMap = new Map<number, Map<number, number>>();
  const normalizedEntries = monthlyReturns
    .map(({ period, return: ret }) => {
      const parsed = parseMonthlyPeriod(period);
      if (!parsed) {
        return null;
      }

      const { year, month } = parsed;
      if (!yearMap.has(year)) {
        yearMap.set(year, new Map());
      }
      yearMap.get(year)?.set(month, ret);

      return {
        period: `${year}-${String(month).padStart(2, "0")}`,
        return: ret,
      };
    })
    .filter((entry): entry is { period: string; return: number } => entry !== null);

  const rows: MonthlyHeatmapRow[] = Array.from(yearMap.entries())
    .sort((left, right) => left[0] - right[0])
    .map(([year, months]) => ({ year, months }));

  const returns = normalizedEntries.map((entry) => entry.return);
  const maxAbsReturn = returns.length > 0 ? Math.max(...returns.map((value) => Math.abs(value))) : 0;
  const positiveMonths = returns.filter((value) => value > 0).length;
  const averageMonthReturn =
    returns.length > 0 ? returns.reduce((sum, value) => sum + value, 0) / returns.length : 0;
  const bestMonth =
    normalizedEntries.length > 0
      ? normalizedEntries.reduce((best, entry) => (entry.return > best.return ? entry : best))
      : null;
  const worstMonth =
    normalizedEntries.length > 0
      ? normalizedEntries.reduce((worst, entry) => (entry.return < worst.return ? entry : worst))
      : null;

  return {
    rows,
    maxAbsReturn,
    totalMonths: normalizedEntries.length,
    positiveMonths,
    averageMonthReturn,
    bestMonth,
    worstMonth,
  };
}

function parseMonthlyPeriod(period: string): { year: number; month: number } | null {
  if (/^\d{4}-\d{2}$/.test(period)) {
    return {
      year: Number(period.slice(0, 4)),
      month: Number(period.slice(5, 7)),
    };
  }

  const tupleMatch = period.match(/^\((\d{4}),\s*(\d{1,2})\)$/);
  if (tupleMatch) {
    return {
      year: Number(tupleMatch[1]),
      month: Number(tupleMatch[2]),
    };
  }

  return null;
}
