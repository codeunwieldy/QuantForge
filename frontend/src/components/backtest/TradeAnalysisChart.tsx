"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ColorType,
  LineSeries,
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  LineStyle,
} from "lightweight-charts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn, formatCurrency, formatNumber, formatPercent } from "@/lib/utils";
import type {
  TradeDetailResponse,
  TradeOverlayAnnotation,
  TradeOverlayZone,
} from "@/types/backtest";

type DrawingTool = "none" | "trendline" | "horizontal_line" | "note_pin" | "measurement";

interface ChartPoint {
  time: number;
  price: number;
}

interface Drawing {
  id: string;
  type: Exclude<DrawingTool, "none">;
  points: ChartPoint[];
  label: string;
}

interface OverlayLayout {
  zones: Array<TradeOverlayZone & { left: number; top: number; width: number; height: number }>;
  annotations: Array<TradeOverlayAnnotation & { x: number; y: number }>;
  drawings: Array<Drawing & { pixels: Array<{ x: number; y: number }> }>;
}

function toChartTime(value?: string | null): number | null {
  if (!value) {
    return null;
  }
  const parsed = new Date(value).getTime();
  if (!Number.isFinite(parsed)) {
    return null;
  }
  return Math.floor(parsed / 1000);
}

function fromChartTime(value: number): string {
  return new Date(value * 1000).toISOString();
}

function formatTradeTimestamp(value?: string | null) {
  if (!value) {
    return "n/a";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function TradeAnalysisChart({ detail }: { detail: TradeDetailResponse }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartHostRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof createChart> | null>(null);
  const candleSeriesRef = useRef<any>(null);
  const [activeTool, setActiveTool] = useState<DrawingTool>("none");
  const [draftPoints, setDraftPoints] = useState<ChartPoint[]>([]);
  const [drawings, setDrawings] = useState<Drawing[]>([]);
  const [overlayLayout, setOverlayLayout] = useState<OverlayLayout>({
    zones: [],
    annotations: [],
    drawings: [],
  });
  const [showSeries, setShowSeries] = useState(true);
  const [showLevels, setShowLevels] = useState(true);
  const [showZones, setShowZones] = useState(true);
  const [showAnnotations, setShowAnnotations] = useState(true);
  const [showMarkers, setShowMarkers] = useState(true);

  const candles = useMemo(
    () =>
      detail.candles
        .map((candle) => {
          const time = toChartTime(candle.timestamp ?? candle.date ?? null);
          if (time == null) {
            return null;
          }
          return {
            time,
            open: candle.open,
            high: candle.high,
            low: candle.low,
            close: candle.close,
            volume: candle.volume,
          };
        })
        .filter((item): item is NonNullable<typeof item> => item !== null),
    [detail.candles]
  );

  const visibleRange = useMemo(() => {
    const from = toChartTime(detail.window.zoom_start);
    const to = toChartTime(detail.window.zoom_end);
    return from != null && to != null ? { from, to } : null;
  }, [detail.window.zoom_end, detail.window.zoom_start]);

  const recalcOverlayLayout = useCallback(() => {
    const chart = chartRef.current;
    const candleSeries = candleSeriesRef.current;
    const container = chartHostRef.current;
    if (!chart || !candleSeries || !container) {
      return;
    }

    const zones = showZones
      ? detail.overlays.zones
          .map((zone) => {
            const x1 = chart.timeScale().timeToCoordinate(toChartTime(zone.start_time) as any);
            const x2 = chart.timeScale().timeToCoordinate(toChartTime(zone.end_time) as any);
            const y1 = candleSeries.priceToCoordinate(zone.upper);
            const y2 = candleSeries.priceToCoordinate(zone.lower);
            if ([x1, x2, y1, y2].some((value) => value == null)) {
              return null;
            }
            const leftX = Math.min(x1 as number, x2 as number);
            const rightX = Math.max(x1 as number, x2 as number);
            const topY = Math.min(y1 as number, y2 as number);
            const bottomY = Math.max(y1 as number, y2 as number);
            return {
              ...zone,
              left: leftX,
              top: topY,
              width: Math.max(rightX - leftX, 6),
              height: Math.max(bottomY - topY, 6),
            };
          })
          .filter((zone): zone is NonNullable<typeof zone> => zone !== null)
      : [];

    const annotations = showAnnotations
      ? detail.overlays.annotations
          .map((annotation) => {
            const x = chart.timeScale().timeToCoordinate(toChartTime(annotation.time) as any);
            const y = candleSeries.priceToCoordinate(annotation.price);
            if (x == null || y == null) {
              return null;
            }
            return { ...annotation, x, y };
          })
          .filter((annotation): annotation is NonNullable<typeof annotation> => annotation !== null)
      : [];

    const drawingLayout = drawings
      .map((drawing) => {
        const pixels = drawing.points
          .map((point) => {
            const x = chart.timeScale().timeToCoordinate(point.time as any);
            const y = candleSeries.priceToCoordinate(point.price);
            if (x == null || y == null) {
              return null;
            }
            return { x, y };
          })
          .filter((point): point is NonNullable<typeof point> => point !== null);

        return pixels.length === drawing.points.length ? { ...drawing, pixels } : null;
      })
      .filter((drawing): drawing is NonNullable<typeof drawing> => drawing !== null);

    setOverlayLayout({ zones, annotations, drawings: drawingLayout });
  }, [detail.overlays.annotations, detail.overlays.zones, drawings, showAnnotations, showZones]);

  const handleChartClick = useCallback(
    (param: any) => {
      const candleSeries = candleSeriesRef.current;
      if (activeTool === "none" || !param?.point || !param?.time || !candleSeries) {
        return;
      }

      const price = candleSeries.coordinateToPrice(param.point.y);
      if (price == null) {
        return;
      }

      const point = { time: Number(param.time), price: Number(price) };

      if (activeTool === "horizontal_line") {
        setDrawings((current) => [
          ...current,
          {
            id: `drawing-${current.length + 1}`,
            type: "horizontal_line",
            points: [point],
            label: `Line ${current.length + 1}`,
          },
        ]);
        return;
      }

      if (activeTool === "note_pin") {
        setDrawings((current) => [
          ...current,
          {
            id: `drawing-${current.length + 1}`,
            type: "note_pin",
            points: [point],
            label: `Note ${current.length + 1}`,
          },
        ]);
        return;
      }

      setDraftPoints((current) => {
        const next = [...current, point];
        if (next.length < 2) {
          return next;
        }
        setDrawings((drawingsCurrent) => [
          ...drawingsCurrent,
          {
            id: `drawing-${drawingsCurrent.length + 1}`,
            type: activeTool,
            points: next,
            label: `${activeTool === "measurement" ? "Measure" : "Trend"} ${drawingsCurrent.length + 1}`,
          },
        ]);
        return [];
      });
    },
    [activeTool]
  );

  useEffect(() => {
    if (!chartHostRef.current || candles.length === 0) {
      return;
    }

    const chart = createChart(chartHostRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "rgba(255,255,255,0.72)",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(255,255,255,0.04)" },
        horzLines: { color: "rgba(255,255,255,0.04)" },
      },
      width: chartHostRef.current.clientWidth,
      height: 560,
      rightPriceScale: {
        borderColor: "rgba(255,255,255,0.12)",
      },
      timeScale: {
        borderColor: "rgba(255,255,255,0.12)",
        timeVisible: true,
        secondsVisible: false,
      },
      crosshair: {
        vertLine: { color: "rgba(255,255,255,0.25)", style: LineStyle.Dashed },
        horzLine: { color: "rgba(255,255,255,0.25)", style: LineStyle.Dashed },
      },
    });
    chartRef.current = chart;

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#22c55e",
      downColor: "#ef4444",
      borderUpColor: "#22c55e",
      borderDownColor: "#ef4444",
      wickUpColor: "#86efac",
      wickDownColor: "#fca5a5",
      priceFormat: {
        type: "price",
        precision: 2,
        minMove: 0.01,
      },
    });
    candleSeriesRef.current = candleSeries;
    candleSeries.setData(candles as any);

    const lineSeries: any[] = [];
    let markerPlugin: any = null;
    if (showSeries) {
      detail.overlays.series.forEach((overlaySeries) => {
        const series = chart.addSeries(LineSeries, {
          color: overlaySeries.color,
          lineWidth: 2,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        series.setData(
          overlaySeries.points
            .map((point) => {
              const time = toChartTime(point.time);
              return time == null ? null : { time, value: point.value };
            })
            .filter((point): point is NonNullable<typeof point> => point !== null) as any
        );
        lineSeries.push(series);
      });
    }

    const priceLines = showLevels
      ? detail.overlays.lines.map((line) =>
          candleSeries.createPriceLine({
            price: line.value,
            color: line.color,
            lineWidth: 1,
            lineStyle:
              line.style === "dashed"
                ? LineStyle.Dashed
                : line.style === "dotted"
                ? LineStyle.Dotted
                : LineStyle.Solid,
            title: line.label,
            axisLabelVisible: true,
          })
        )
      : [];

    if (showMarkers) {
      const markers = detail.overlays.markers
        .map((marker) => {
          const time = toChartTime(marker.time);
          return time == null
            ? null
            : {
                time: time as any,
                position: marker.position as any,
                color: marker.color,
                shape: marker.shape as any,
                text: marker.text,
              };
        })
        .filter((marker): marker is NonNullable<typeof marker> => marker !== null);
      markerPlugin = createSeriesMarkers(
        candleSeries as any,
        markers as any
      );
    }

    if (visibleRange) {
      chart.timeScale().setVisibleRange(visibleRange as any);
    } else {
      chart.timeScale().fitContent();
    }

    chart.subscribeClick(handleChartClick);
    chart.timeScale().subscribeVisibleLogicalRangeChange(() => recalcOverlayLayout());
    chart.subscribeCrosshairMove(() => recalcOverlayLayout());

    const resizeObserver = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) {
        return;
      }
      chart.applyOptions({ width: entry.contentRect.width });
      window.requestAnimationFrame(recalcOverlayLayout);
    });
    resizeObserver.observe(chartHostRef.current);
    window.requestAnimationFrame(recalcOverlayLayout);

    return () => {
      resizeObserver.disconnect();
      chart.unsubscribeClick(handleChartClick);
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      markerPlugin = null;
      lineSeries.splice(0, lineSeries.length);
      priceLines.splice(0, priceLines.length);
    };
  }, [
    candles,
    detail.overlays.lines,
    detail.overlays.markers,
    detail.overlays.series,
    handleChartClick,
    recalcOverlayLayout,
    showLevels,
    showMarkers,
    showSeries,
    visibleRange,
  ]);

  useEffect(() => {
    recalcOverlayLayout();
  }, [recalcOverlayLayout]);

  const pnlPositive = detail.trade.pnl >= 0;

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_320px]" ref={containerRef}>
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="text-base">
                {detail.trade.symbol} Trade Drilldown
              </CardTitle>
              <p className="text-xs text-muted-foreground">
                Full-session candlestick view with strategy overlays and session-only research drawings.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant={showSeries ? "secondary" : "outline"} size="sm" onClick={() => setShowSeries((value) => !value)}>
                Indicators
              </Button>
              <Button variant={showLevels ? "secondary" : "outline"} size="sm" onClick={() => setShowLevels((value) => !value)}>
                Levels
              </Button>
              <Button variant={showZones ? "secondary" : "outline"} size="sm" onClick={() => setShowZones((value) => !value)}>
                Zones
              </Button>
              <Button variant={showMarkers ? "secondary" : "outline"} size="sm" onClick={() => setShowMarkers((value) => !value)}>
                Markers
              </Button>
              <Button variant={showAnnotations ? "secondary" : "outline"} size="sm" onClick={() => setShowAnnotations((value) => !value)}>
                Callouts
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  if (visibleRange && chartRef.current) {
                    chartRef.current.timeScale().setVisibleRange(visibleRange as any);
                  } else {
                    chartRef.current?.timeScale().fitContent();
                  }
                  window.requestAnimationFrame(recalcOverlayLayout);
                }}
              >
                Reset View
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {(["trendline", "horizontal_line", "note_pin", "measurement"] as const).map((tool) => (
              <Button
                key={tool}
                variant={activeTool === tool ? "secondary" : "outline"}
                size="sm"
                onClick={() => {
                  setActiveTool((current) => (current === tool ? "none" : tool));
                  setDraftPoints([]);
                }}
              >
                {tool.replace("_", " ")}
              </Button>
            ))}
            <Button variant="ghost" size="sm" onClick={() => { setDrawings([]); setDraftPoints([]); }}>
              Clear Drawings
            </Button>
          </div>

          <div className="relative overflow-hidden rounded-lg border border-border/60 bg-background">
            <div ref={chartHostRef} className="min-h-[560px] w-full" />
            <div className="pointer-events-none absolute inset-0">
              {overlayLayout.zones.map((zone) => (
                <div
                  key={zone.id}
                  className="absolute rounded-sm border border-white/10"
                  style={{
                    left: zone.left,
                    top: zone.top,
                    width: zone.width,
                    height: zone.height,
                    background: zone.color,
                  }}
                >
                  <span className="absolute left-1 top-1 rounded bg-black/40 px-1 py-0.5 text-[10px] text-white/80">
                    {zone.label}
                  </span>
                </div>
              ))}

              {overlayLayout.annotations.map((annotation) => (
                <div
                  key={annotation.id}
                  className={cn(
                    "absolute max-w-[220px] rounded-md border border-border/60 bg-black/75 px-2 py-1 text-[11px] shadow-lg",
                    annotation.anchor === "bottom" ? "-translate-y-0" : "-translate-y-full"
                  )}
                  style={{ left: annotation.x + 8, top: annotation.y + (annotation.anchor === "bottom" ? 8 : -8) }}
                >
                  <p className="font-semibold text-white">{annotation.title}</p>
                  <p className="text-white/75">{annotation.body}</p>
                </div>
              ))}

              <svg className="absolute inset-0 h-full w-full">
                {overlayLayout.drawings.map((drawing) => {
                  if (drawing.type === "horizontal_line" && drawing.pixels[0]) {
                    const point = drawing.pixels[0];
                    return (
                      <g key={drawing.id}>
                        <line x1={0} x2="100%" y1={point.y} y2={point.y} stroke="#f8fafc" strokeDasharray="6 6" strokeWidth={1.5} />
                        <text x={12} y={point.y - 6} fill="#f8fafc" fontSize="11">
                          {drawing.label}
                        </text>
                      </g>
                    );
                  }
                  if (drawing.type === "note_pin" && drawing.pixels[0]) {
                    const point = drawing.pixels[0];
                    return (
                      <g key={drawing.id}>
                        <circle cx={point.x} cy={point.y} r={4} fill="#f8fafc" />
                        <text x={point.x + 8} y={point.y - 8} fill="#f8fafc" fontSize="11">
                          {drawing.label}
                        </text>
                      </g>
                    );
                  }
                  if (drawing.pixels.length === 2) {
                    const [start, end] = drawing.pixels;
                    const deltaPrice = drawing.points[1].price - drawing.points[0].price;
                    const pct = drawing.points[0].price === 0 ? 0 : deltaPrice / drawing.points[0].price;
                    return (
                      <g key={drawing.id}>
                        <line x1={start.x} y1={start.y} x2={end.x} y2={end.y} stroke="#f8fafc" strokeWidth={1.5} />
                        <circle cx={start.x} cy={start.y} r={3} fill="#f8fafc" />
                        <circle cx={end.x} cy={end.y} r={3} fill="#f8fafc" />
                        <text x={(start.x + end.x) / 2 + 8} y={(start.y + end.y) / 2 - 8} fill="#f8fafc" fontSize="11">
                          {drawing.type === "measurement"
                            ? `${formatNumber(deltaPrice)} / ${formatPercent(pct)}`
                            : drawing.label}
                        </text>
                      </g>
                    );
                  }
                  return null;
                })}
              </svg>
            </div>
          </div>

          {draftPoints.length === 1 && (
            <p className="text-xs text-muted-foreground">
              Click a second point to finish the {activeTool.replace("_", " ")} drawing.
            </p>
          )}
        </CardContent>
      </Card>

      <div className="space-y-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Trade Summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Entry</span>
              <span className="font-mono">{formatTradeTimestamp(detail.trade.entry_timestamp)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Exit</span>
              <span className="font-mono">{formatTradeTimestamp(detail.trade.exit_timestamp)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Action</span>
              <Badge variant="outline">{detail.trade.action}</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Qty</span>
              <span className="font-mono">{detail.trade.quantity}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">PnL</span>
              <span className={cn("font-mono font-semibold", pnlPositive ? "text-green-400" : "text-red-400")}>
                {formatCurrency(detail.trade.pnl)}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">PnL %</span>
              <span className={cn("font-mono", pnlPositive ? "text-green-400" : "text-red-400")}>
                {formatPercent(detail.trade.pnl_pct)}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Exit Reason</span>
              <span>{detail.trade.exit_reason ?? "n/a"}</span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Visible Overlays</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap gap-2">
              {detail.overlays.lines.map((line) => (
                <Badge key={line.id} variant="secondary" className="text-[11px]">
                  {line.label}: ${formatNumber(line.value)}
                </Badge>
              ))}
            </div>
            <div className="space-y-2 text-xs text-muted-foreground">
              <p>Session window: {formatTradeTimestamp(detail.window.session_start)} to {formatTradeTimestamp(detail.window.session_end)}</p>
              <p>Zoom window: {formatTradeTimestamp(detail.window.zoom_start)} to {formatTradeTimestamp(detail.window.zoom_end)}</p>
              <p>Drawing mode is session-only and clears when you leave this page.</p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Strategy Callouts</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {detail.overlays.annotations.length === 0 ? (
              <p className="text-sm text-muted-foreground">No chart annotations were available for this trade.</p>
            ) : (
              detail.overlays.annotations.map((annotation) => (
                <div key={annotation.id} className="rounded-md border border-border/60 bg-muted/10 p-3">
                  <p className="text-sm font-semibold">{annotation.title}</p>
                  <p className="text-[11px] text-muted-foreground">{formatTradeTimestamp(annotation.time)}</p>
                  <p className="mt-1 text-sm text-muted-foreground">{annotation.body}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
