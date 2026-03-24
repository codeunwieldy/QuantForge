"use client";

import { useMemo } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Cell,
} from "recharts";
import type { EquityCurvePoint } from "@/types/backtest";

interface ReturnDistributionProps {
  equityCurve: EquityCurvePoint[];
  height?: number;
  bins?: number;
}

export function ReturnDistribution({
  equityCurve,
  height = 300,
  bins = 40,
}: ReturnDistributionProps) {
  const histogramData = useMemo(() => {
    if (equityCurve.length < 2) return [];

    const returns: number[] = [];
    for (let i = 1; i < equityCurve.length; i++) {
      const prev = equityCurve[i - 1].equity;
      const curr = equityCurve[i].equity;
      if (prev > 0) {
        returns.push(((curr - prev) / prev) * 100);
      }
    }

    if (returns.length === 0) return [];

    const min = Math.min(...returns);
    const max = Math.max(...returns);
    const range = max - min;
    if (range === 0) return [];

    const binWidth = range / bins;
    const histogram: { range: string; center: number; count: number }[] = [];

    for (let i = 0; i < bins; i++) {
      const binStart = min + i * binWidth;
      const binEnd = binStart + binWidth;
      const center = (binStart + binEnd) / 2;
      const count = returns.filter(
        (r) => r >= binStart && (i === bins - 1 ? r <= binEnd : r < binEnd)
      ).length;
      histogram.push({
        range: `${binStart.toFixed(2)}% to ${binEnd.toFixed(2)}%`,
        center: parseFloat(center.toFixed(3)),
        count,
      });
    }

    return histogram;
  }, [equityCurve, bins]);

  if (histogramData.length === 0) {
    return (
      <div
        className="flex items-center justify-center text-sm text-muted-foreground"
        style={{ height }}
      >
        Not enough data for return distribution.
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={histogramData} margin={{ top: 5, right: 10, left: -10, bottom: 5 }}>
        <XAxis
          dataKey="center"
          tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
          tickFormatter={(v: number) => `${v.toFixed(1)}%`}
          axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
          tickLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          tick={{ fill: "rgba(255,255,255,0.5)", fontSize: 10 }}
          axisLine={{ stroke: "rgba(255,255,255,0.1)" }}
          tickLine={false}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: "hsl(var(--card))",
            border: "1px solid hsl(var(--border))",
            borderRadius: "6px",
            fontSize: "12px",
            color: "hsl(var(--foreground))",
          }}
          labelFormatter={(_, payload) => {
            if (payload?.[0]) return payload[0].payload.range;
            return "";
          }}
          formatter={(value: number) => [value, "Count"]}
        />
        <ReferenceLine x={0} stroke="rgba(255,255,255,0.3)" strokeDasharray="3 3" />
        <Bar dataKey="count" radius={[2, 2, 0, 0]} maxBarSize={12}>
          {histogramData.map((entry, index) => (
            <Cell
              key={`cell-${index}`}
              fill={entry.center >= 0 ? "rgba(34, 197, 94, 0.7)" : "rgba(239, 68, 68, 0.7)"}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
