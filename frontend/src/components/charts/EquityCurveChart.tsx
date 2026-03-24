"use client";

import { useEffect, useRef, useMemo } from "react";
import { createChart, ColorType, LineStyle, AreaSeries } from "lightweight-charts";
import type { EquityCurvePoint } from "@/types/backtest";

interface EquityCurveChartProps {
  data: EquityCurvePoint[];
  height?: number;
}

export function EquityCurveChart({ data, height = 300 }: EquityCurveChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof createChart> | null>(null);

  const seriesData = useMemo(() => {
    return data.map((point) => ({
      time: point.date as string,
      value: point.equity,
    }));
  }, [data]);

  useEffect(() => {
    if (!containerRef.current || seriesData.length === 0) return;

    const chart = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "rgba(255, 255, 255, 0.5)",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(255, 255, 255, 0.04)" },
        horzLines: { color: "rgba(255, 255, 255, 0.04)" },
      },
      width: containerRef.current.clientWidth,
      height,
      rightPriceScale: {
        borderColor: "rgba(255, 255, 255, 0.1)",
      },
      timeScale: {
        borderColor: "rgba(255, 255, 255, 0.1)",
        timeVisible: false,
      },
      crosshair: {
        horzLine: {
          color: "rgba(255, 255, 255, 0.2)",
          style: LineStyle.Dashed,
        },
        vertLine: {
          color: "rgba(255, 255, 255, 0.2)",
          style: LineStyle.Dashed,
        },
      },
    });

    chartRef.current = chart;

    const series = chart.addSeries(AreaSeries, {
      topColor: "rgba(59, 130, 246, 0.3)",
      bottomColor: "rgba(59, 130, 246, 0.02)",
      lineColor: "rgba(59, 130, 246, 1)",
      lineWidth: 2,
      priceFormat: {
        type: "custom",
        formatter: (price: number) => `$${price.toLocaleString(undefined, { maximumFractionDigits: 0 })}`,
      },
    });

    series.setData(seriesData as any);
    chart.timeScale().fitContent();

    const resizeObserver = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (entry) {
        chart.applyOptions({ width: entry.contentRect.width });
      }
    });

    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, [seriesData, height]);

  if (data.length === 0) {
    return (
      <div className="flex items-center justify-center text-sm text-muted-foreground" style={{ height }}>
        No equity curve data available.
      </div>
    );
  }

  return <div ref={containerRef} />;
}
