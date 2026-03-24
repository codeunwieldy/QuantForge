"use client";

import { useMemo } from "react";
import {
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Cell,
} from "recharts";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { useBacktestTrades } from "@/hooks/useBacktest";
import { formatCurrency } from "@/lib/utils";
import type { TradeRecord } from "@/types/backtest";

interface TradeScatterPlotProps {
  backtestId: string;
  height?: number;
}

export function TradeScatterPlot({ backtestId, height = 300 }: TradeScatterPlotProps) {
  const { data, isLoading, error, refetch } = useBacktestTrades(backtestId, 1);
  const trades: TradeRecord[] = data?.items ?? [];

  const scatterData = useMemo(() => {
    return trades.map((trade, i) => ({
      x: i + 1,
      y: trade.pnl,
      symbol: trade.symbol,
      holdPeriod: trade.hold_period,
      pnlPct: trade.pnl_pct,
    }));
  }, [trades]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center text-sm text-muted-foreground" style={{ height }}>
        Loading trades...
      </div>
    );
  }

  if (error) {
    return (
      <div style={{ height }}>
        <QueryErrorState
          title="Unable to load trade scatter"
          error={error}
          onRetry={() => refetch()}
          className="h-full"
        />
      </div>
    );
  }

  if (scatterData.length === 0) {
    return (
      <div className="flex items-center justify-center text-sm text-muted-foreground" style={{ height }}>
        No trade data available.
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={height}>
      <ScatterChart margin={{ top: 5, right: 10, left: -10, bottom: 5 }}>
        <XAxis
          type="number"
          dataKey="x"
          name="Trade #"
          tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
          axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
          tickLine={false}
          label={{ value: "Trade #", position: "insideBottom", offset: -5, fill: "rgba(255,255,255,0.4)", fontSize: 10 }}
        />
        <YAxis
          type="number"
          dataKey="y"
          name="PnL"
          tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
          axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
          tickLine={false}
          tickFormatter={(v: number) => formatCurrency(v)}
          label={{ value: "PnL ($)", angle: -90, position: "insideLeft", fill: "rgba(255,255,255,0.4)", fontSize: 10 }}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: "hsl(var(--card))",
            border: "1px solid hsl(var(--border))",
            borderRadius: "6px",
            fontSize: "12px",
            color: "hsl(var(--foreground))",
          }}
          formatter={(value: number, name: string) => {
            if (name === "PnL") return [formatCurrency(value), name];
            return [value, name];
          }}
          labelFormatter={(label) => `Trade #${label}`}
          content={({ active, payload }) => {
            if (!active || !payload?.length) return null;
            const d = payload[0].payload;
            return (
              <div className="rounded-md border bg-card p-2 text-xs shadow-md space-y-0.5">
                <p className="font-semibold">{d.symbol} - Trade #{d.x}</p>
                <p>PnL: <span className={d.y >= 0 ? "text-green-400" : "text-red-400"}>{formatCurrency(d.y)}</span></p>
                <p>Return: {(d.pnlPct * 100).toFixed(2)}%</p>
                <p>Hold: {d.holdPeriod}d</p>
              </div>
            );
          }}
        />
        <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" strokeDasharray="3 3" />
        <Scatter name="Trades" data={scatterData}>
          {scatterData.map((entry, index) => (
            <Cell
              key={`cell-${index}`}
              fill={entry.y >= 0 ? "rgba(34, 197, 94, 0.8)" : "rgba(239, 68, 68, 0.8)"}
              r={4}
            />
          ))}
        </Scatter>
      </ScatterChart>
    </ResponsiveContainer>
  );
}
