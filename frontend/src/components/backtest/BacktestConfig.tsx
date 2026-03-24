"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ChevronDown, ChevronUp, Loader2, Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useProviderStatus, useUniverses } from "@/hooks/useData";

const backtestSchema = z.object({
  frequency: z.enum(["1d", "5m"]),
  start_date: z.string().min(1),
  end_date: z.string().min(1),
  start_datetime: z.string().optional(),
  end_datetime: z.string().optional(),
  symbols: z.string().optional(),
  universe_mode: z.enum(["static", "snapshot"]),
  universe_name: z.string().optional(),
  data_provider: z.enum(["local", "polygon"]),
  timezone: z.string().min(1),
  session_start: z.string().min(1),
  session_end: z.string().min(1),
  initial_capital: z.number().positive(),
  benchmark_symbol: z.string().optional(),
  engine: z.enum(["vectorized", "event_driven", "market_replay"]),
  commission_model: z.enum(["fixed", "per_share", "percentage"]),
  commission_value: z.number().min(0),
  slippage_model: z.enum(["fixed", "volume_share", "spread"]),
  slippage_value: z.number().min(0),
  max_position_pct: z.number().min(0).max(1),
  max_portfolio_heat: z.number().min(0).max(1),
  drawdown_halt_threshold: z.number().min(0).max(1),
});

type BacktestFormData = z.infer<typeof backtestSchema>;

interface BacktestConfigProps {
  strategyId: string;
  strategy?: {
    source_code?: string;
    compiled_ir?: Record<string, unknown> | null;
  };
  onSubmit: (data: { strategy_id: string; engine: string; config: unknown }) => void;
  loading?: boolean;
}

export function BacktestConfigForm({ strategyId, strategy, onSubmit, loading }: BacktestConfigProps) {
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [presetAppliedFor, setPresetAppliedFor] = useState<string | null>(null);
  const { data: providerStatus } = useProviderStatus();
  const { data: universesData } = useUniverses();

  const {
    register,
    handleSubmit,
    setValue,
    watch,
  } = useForm<BacktestFormData>({
    resolver: zodResolver(backtestSchema),
    defaultValues: {
      frequency: "1d",
      start_date: "2020-01-02",
      end_date: "2023-12-31",
      start_datetime: "2020-01-02T04:00",
      end_datetime: "2023-12-31T10:30",
      symbols: "AAPL,MSFT",
      universe_mode: "static",
      universe_name: "nasdaq100",
      data_provider: "local",
      timezone: "America/New_York",
      session_start: "09:30",
      session_end: "10:30",
      initial_capital: 1000000,
      benchmark_symbol: "",
      engine: "vectorized",
      commission_model: "per_share",
      commission_value: 0.005,
      slippage_model: "fixed",
      slippage_value: 5.0,
      max_position_pct: 0.1,
      max_portfolio_heat: 1.0,
      drawdown_halt_threshold: 0.25,
    },
  });

  const frequency = watch("frequency");
  const universeMode = watch("universe_mode");
  const engine = watch("engine");
  const availableUniverses = universesData?.items ?? [];
  const polygonConfigured = !!providerStatus?.polygon?.configured;
  const supportsTradePlans =
    strategy?.compiled_ir?.supports_trade_plans === true ||
    (strategy?.source_code ?? "").includes("OpeningLong5mNasdaq100");

  useEffect(() => {
    if (frequency === "5m" && engine === "vectorized") {
      setValue("engine", "event_driven");
    }
  }, [engine, frequency, setValue]);

  useEffect(() => {
    if (!supportsTradePlans || presetAppliedFor === strategyId) {
      return;
    }

    setValue("frequency", "5m");
    setValue("engine", "event_driven");
    setValue("universe_mode", "snapshot");
    setValue("universe_name", "nasdaq100");
    setValue("timezone", "America/New_York");
    setValue("session_start", "09:30");
    setValue("session_end", "10:30");
    setValue("data_provider", polygonConfigured ? "polygon" : "local");
    setPresetAppliedFor(strategyId);
  }, [polygonConfigured, presetAppliedFor, setValue, strategyId, supportsTradePlans]);

  const onFormSubmit = (data: BacktestFormData) => {
    const symbolList =
      data.universe_mode === "static"
        ? (data.symbols ?? "")
            .split(",")
            .map((symbol) => symbol.trim().toUpperCase())
            .filter(Boolean)
        : [];

    const startDate = data.frequency === "5m" && data.start_datetime ? data.start_datetime.slice(0, 10) : data.start_date;
    const endDate = data.frequency === "5m" && data.end_datetime ? data.end_datetime.slice(0, 10) : data.end_date;

    onSubmit({
      strategy_id: strategyId,
      engine: data.engine,
      config: {
        start_date: startDate,
        end_date: endDate,
        start_datetime: data.frequency === "5m" ? data.start_datetime || undefined : undefined,
        end_datetime: data.frequency === "5m" ? data.end_datetime || undefined : undefined,
        symbols: symbolList,
        initial_capital: data.initial_capital,
        benchmark_symbol: data.benchmark_symbol || undefined,
        frequency: data.frequency,
        timezone: data.timezone,
        session_start: data.session_start,
        session_end: data.session_end,
        universe_mode: data.universe_mode,
        universe_name: data.universe_mode === "snapshot" ? data.universe_name || undefined : undefined,
        data_provider: data.data_provider,
        commission_model: data.commission_model,
        commission_value: data.commission_value,
        slippage_model: data.slippage_model,
        slippage_value: data.slippage_value,
        max_position_pct: data.max_position_pct,
        max_portfolio_heat: data.max_portfolio_heat,
        drawdown_halt_threshold: data.drawdown_halt_threshold,
        max_sector_concentration: 0.3,
        allow_short: false,
        borrow_rate_bps: 50,
      },
    });
  };

  return (
    <form onSubmit={handleSubmit(onFormSubmit)}>
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Range & Universe</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label className="text-xs">Frequency</Label>
                <Select value={frequency} onValueChange={(value: "1d" | "5m") => setValue("frequency", value)}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="1d">Daily</SelectItem>
                    <SelectItem value="5m">5 Minute</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="text-xs">Universe Mode</Label>
                <Select value={universeMode} onValueChange={(value: "static" | "snapshot") => setValue("universe_mode", value)}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="static">Static Symbols</SelectItem>
                    <SelectItem value="snapshot">Universe Snapshot</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            {frequency === "5m" ? (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label className="text-xs">Start Timestamp</Label>
                  <Input type="datetime-local" {...register("start_datetime")} />
                </div>
                <div>
                  <Label className="text-xs">End Timestamp</Label>
                  <Input type="datetime-local" {...register("end_datetime")} />
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label className="text-xs">Start Date</Label>
                  <Input type="date" {...register("start_date")} />
                </div>
                <div>
                  <Label className="text-xs">End Date</Label>
                  <Input type="date" {...register("end_date")} />
                </div>
              </div>
            )}

            {universeMode === "static" ? (
              <div>
                <Label className="text-xs">Symbols (comma-separated)</Label>
                <Input {...register("symbols")} placeholder="AAPL, MSFT, GOOGL" />
              </div>
            ) : (
              <div>
                <Label className="text-xs">Universe Snapshot</Label>
                <Select
                  value={watch("universe_name") || "nasdaq100"}
                  onValueChange={(value) => setValue("universe_name", value)}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="Choose a universe" />
                  </SelectTrigger>
                  <SelectContent>
                    {availableUniverses.map((universe: any) => (
                      <SelectItem key={universe.name} value={universe.name}>
                        {universe.name} ({universe.latest_symbol_count})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label className="text-xs">Timezone</Label>
                <Input {...register("timezone")} />
              </div>
              <div>
                <Label className="text-xs">Initial Capital ($)</Label>
                <Input type="number" {...register("initial_capital", { valueAsNumber: true })} />
              </div>
            </div>

            <div>
              <Label className="text-xs">Benchmark Symbol (optional)</Label>
              <Input {...register("benchmark_symbol")} placeholder="SPY" />
            </div>

            {supportsTradePlans && (
              <div className="rounded-md border border-border/60 bg-muted/20 px-3 py-2 text-xs text-muted-foreground">
                Intraday preset loaded for this strategy: 5-minute bars, Nasdaq-100 universe snapshots,
                event-driven execution, and a 09:30-10:30 ET trading window.
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Execution & Data</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <Label className="text-xs">Simulation Engine</Label>
              <Select
                value={engine}
                onValueChange={(value: "vectorized" | "event_driven" | "market_replay") => setValue("engine", value)}
              >
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  {frequency === "1d" && <SelectItem value="vectorized">Vectorized (fastest)</SelectItem>}
                  <SelectItem value="event_driven">Event-Driven</SelectItem>
                  <SelectItem value="market_replay">Market Replay</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label className="text-xs">Data Provider</Label>
                <Select value={watch("data_provider")} onValueChange={(value: "local" | "polygon") => setValue("data_provider", value)}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="local">Local Parquet</SelectItem>
                    <SelectItem value="polygon">Massive (Polygon)</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="text-xs">Session Window</Label>
                <div className="grid grid-cols-2 gap-2">
                  <Input type="time" {...register("session_start")} />
                  <Input type="time" {...register("session_end")} />
                </div>
              </div>
            </div>

            <div className="rounded-md border border-border/60 bg-muted/20 px-3 py-2 text-xs text-muted-foreground">
              <div className="flex items-center justify-between">
                <span>Massive (Polygon) status</span>
                <Badge variant={polygonConfigured ? "default" : "outline"}>
                  {polygonConfigured ? "Configured" : "Missing API key"}
                </Badge>
              </div>
              <p className="mt-2">
                5-minute runs require timestamped data and should use `event_driven` or `market_replay`.
              </p>
              {supportsTradePlans && (
                <p className="mt-2">
                  If you use local parquet for this strategy, sync the full universe on the Data page first.
                </p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label className="text-xs">Commission Model</Label>
                <Select value={watch("commission_model")} onValueChange={(value: any) => setValue("commission_model", value)}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="fixed">Fixed per trade</SelectItem>
                    <SelectItem value="per_share">Per share</SelectItem>
                    <SelectItem value="percentage">Percentage</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="text-xs">Commission Value</Label>
                <Input type="number" step="0.001" {...register("commission_value", { valueAsNumber: true })} />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label className="text-xs">Slippage Model</Label>
                <Select value={watch("slippage_model")} onValueChange={(value: any) => setValue("slippage_model", value)}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="fixed">Fixed (bps)</SelectItem>
                    <SelectItem value="volume_share">Volume-share</SelectItem>
                    <SelectItem value="spread">Spread-based</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="text-xs">Slippage Value</Label>
                <Input type="number" step="0.1" {...register("slippage_value", { valueAsNumber: true })} />
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="mt-4">
        <Button type="button" variant="ghost" size="sm" onClick={() => setShowAdvanced((value) => !value)}>
          {showAdvanced ? <ChevronUp className="mr-1 h-4 w-4" /> : <ChevronDown className="mr-1 h-4 w-4" />}
          Risk Settings
        </Button>

        {showAdvanced && (
          <Card className="mt-2">
            <CardContent className="pt-4 space-y-3">
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <Label className="text-xs">Max Position Size (%)</Label>
                  <Input type="number" step="0.01" {...register("max_position_pct", { valueAsNumber: true })} />
                </div>
                <div>
                  <Label className="text-xs">Max Portfolio Heat (%)</Label>
                  <Input type="number" step="0.01" {...register("max_portfolio_heat", { valueAsNumber: true })} />
                </div>
                <div>
                  <Label className="text-xs">Drawdown Halt (%)</Label>
                  <Input type="number" step="0.01" {...register("drawdown_halt_threshold", { valueAsNumber: true })} />
                </div>
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      <div className="mt-6 flex justify-end">
        <Button type="submit" disabled={loading} size="lg">
          {loading ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Play className="mr-2 h-4 w-4" />}
          Run Backtest
        </Button>
      </div>
    </form>
  );
}
