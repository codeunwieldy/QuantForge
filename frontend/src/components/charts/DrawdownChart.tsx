"use client";

import { useEffect, useRef, useMemo } from "react";
import { createChart, ColorType, LineStyle, AreaSeries } from "lightweight-charts";

interface DrawdownPoint {
  date: string;
  drawdown: number;
}

interface DrawdownChartProps {
  data: DrawdownPoint[];
  height?: number;
}

export function DrawdownChart({ data, height = 300 }: DrawdownChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof createChart> | null>(null);

  const seriesData = useMemo(() => {
    return data.map((point) => ({
      time: point.date as string,
      value: point.drawdown * 100,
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
      topColor: "rgba(239, 68, 68, 0.02)",
      bottomColor: "rgba(239, 68, 68, 0.3)",
      lineColor: "rgba(239, 68, 68, 1)",
      lineWidth: 2,
      priceFormat: {
        type: "custom",
        formatter: (price: number) => `${price.toFixed(1)}%`,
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
        No drawdown data available.
      </div>
    );
  }

  return <div ref={containerRef} />;
}
