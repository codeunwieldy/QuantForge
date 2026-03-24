"use client";

import type { ComponentType } from "react";
import { useMemo, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, Upload } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import {
  useOhlcvPreview,
  useProviderStatus,
  useSyncProviderData,
  useSymbols,
  useUniverses,
  useUploadUniverseCsv,
} from "@/hooks/useData";
import { getApiErrorMessage } from "@/lib/api";
import { cn, formatNumber } from "@/lib/utils";

export function DataWorkspace() {
  const { data: providerStatus, error: providerError, refetch: refetchProvider } = useProviderStatus();
  const { data: universes, error: universeError, refetch: refetchUniverses } = useUniverses();
  const { data: symbolList } = useSymbols();
  const syncMutation = useSyncProviderData();
  const uploadMutation = useUploadUniverseCsv();
  const fileRef = useRef<HTMLInputElement>(null);

  const [provider, setProvider] = useState<"local" | "polygon">("polygon");
  const [syncMode, setSyncMode] = useState<"symbols" | "snapshot">("symbols");
  const [frequency, setFrequency] = useState<"1d" | "5m">("5m");
  const [symbols, setSymbols] = useState("AAPL,MSFT,SPY");
  const [startDate, setStartDate] = useState("2025-01-02");
  const [endDate, setEndDate] = useState("2025-01-10");
  const [startDatetime, setStartDatetime] = useState("2025-01-02T04:00");
  const [endDatetime, setEndDatetime] = useState("2025-01-02T15:55");
  const [universeName, setUniverseName] = useState("nasdaq100");
  const [effectiveDate, setEffectiveDate] = useState("2025-12-22");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const preview = useOhlcvPreview(
    frequency === "5m"
      ? {
          symbols,
          frequency,
          start_datetime: startDatetime,
          end_datetime: endDatetime,
        }
      : {
          symbols,
          frequency,
          start_date: startDate,
          end_date: endDate,
        }
  );

  const symbolCount = useMemo(() => symbols.split(",").map((item) => item.trim()).filter(Boolean).length, [symbols]);
  const selectedUniverse = (universes?.items ?? []).find((item) => item.name === universeName);
  const previewRows = preview.data?.data ?? [];
  const polygonConfigured = !!providerStatus?.polygon?.configured;

  const handleSync = async () => {
    const symbolArray = symbols.split(",").map((symbol) => symbol.trim().toUpperCase()).filter(Boolean);
    await syncMutation.mutateAsync(
      frequency === "5m"
        ? {
            provider,
            symbols: syncMode === "symbols" ? symbolArray : [],
            universe_name: syncMode === "snapshot" ? universeName : undefined,
            frequency,
            start_datetime: startDatetime,
            end_datetime: endDatetime,
          }
        : {
            provider,
            symbols: syncMode === "symbols" ? symbolArray : [],
            universe_name: syncMode === "snapshot" ? universeName : undefined,
            frequency,
            start_date: startDate,
            end_date: endDate,
          }
    );
    preview.refetch();
  };

  const handleUploadUniverse = async () => {
    if (!selectedFile) return;
    await uploadMutation.mutateAsync({
      universe_name: universeName,
      effective_date: effectiveDate || undefined,
      file: selectedFile,
    });
    setSelectedFile(null);
    if (fileRef.current) fileRef.current.value = "";
    await refetchUniverses();
  };

  return (
    <div className="space-y-6">
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Provider Readiness</CardTitle>
          </CardHeader>
          <CardContent>
            {providerError ? (
              <QueryErrorState title="Unable to load provider status" error={providerError} onRetry={() => refetchProvider()} />
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                <StatusTile
                  label="Massive (Polygon)"
                  value={polygonConfigured ? "Configured" : "Missing API key"}
                  tone={polygonConfigured ? "success" : "warning"}
                  detail={providerStatus?.polygon.base_url ?? "n/a"}
                />
                <StatusTile
                  label="Preferred provider"
                  value={provider}
                  tone="neutral"
                  detail={frequency === "5m" ? "Intraday sync and preview are enabled." : "Daily data preview selected."}
                />
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Universe Inventory</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {universeError ? (
              <QueryErrorState title="Unable to load universes" error={universeError} onRetry={() => refetchUniverses()} />
            ) : (
              <div className="space-y-2">
                {(universes?.items ?? []).map((item) => (
                  <div key={item.name} className="rounded-md border px-3 py-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{item.name}</span>
                      <Badge variant="secondary">{item.latest_symbol_count}</Badge>
                    </div>
                    <p className="mt-1 text-muted-foreground">
                      {item.latest_effective_date} | v{item.versions} | {item.source}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.15fr_0.85fr]">
        <Card>
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between gap-3">
              <CardTitle className="text-sm">OHLCV Preview</CardTitle>
              <Badge variant={frequency === "5m" ? "default" : "secondary"}>{frequency}</Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 md:grid-cols-2">
              <div>
                <Label className="text-xs">Sync Scope</Label>
                <Select value={syncMode} onValueChange={(value: "symbols" | "snapshot") => setSyncMode(value)}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="symbols">Static Symbols</SelectItem>
                    <SelectItem value="snapshot">Universe Snapshot</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label className="text-xs">{syncMode === "symbols" ? "Symbols" : "Universe Snapshot"}</Label>
                {syncMode === "symbols" ? (
                  <Input value={symbols} onChange={(e) => setSymbols(e.target.value)} placeholder="AAPL, MSFT, SPY" />
                ) : (
                  <Select value={universeName} onValueChange={setUniverseName}>
                    <SelectTrigger><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {(universes?.items ?? []).map((item) => (
                        <SelectItem key={item.name} value={item.name}>
                          {item.name} ({item.latest_symbol_count})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              </div>
              <div>
                <Label className="text-xs">Frequency</Label>
                <Select value={frequency} onValueChange={(value: "1d" | "5m") => setFrequency(value)}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="5m">5 Minute</SelectItem>
                    <SelectItem value="1d">Daily</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            {frequency === "5m" ? (
              <div className="grid gap-3 md:grid-cols-2">
                <div>
                  <Label className="text-xs">Start Datetime</Label>
                  <Input type="datetime-local" value={startDatetime} onChange={(e) => setStartDatetime(e.target.value)} />
                </div>
                <div>
                  <Label className="text-xs">End Datetime</Label>
                  <Input type="datetime-local" value={endDatetime} onChange={(e) => setEndDatetime(e.target.value)} />
                </div>
              </div>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                <div>
                  <Label className="text-xs">Start Date</Label>
                  <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
                </div>
                <div>
                  <Label className="text-xs">End Date</Label>
                  <Input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
                </div>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              {(symbolList?.symbols ?? []).slice(0, 8).map((symbol) => (
                <Button key={symbol} type="button" variant="outline" size="sm" onClick={() => setSymbols(symbol)}>
                  {symbol}
                </Button>
              ))}
            </div>

            <div className="flex items-center gap-2">
              <Button
                onClick={handleSync}
                disabled={syncMutation.isPending || (syncMode === "symbols" ? symbolCount === 0 : !universeName)}
              >
                {syncMutation.isPending ? <RefreshCw className="mr-2 h-4 w-4 animate-spin" /> : <Upload className="mr-2 h-4 w-4" />}
                Sync from {provider}
              </Button>
              <p className="text-xs text-muted-foreground">
                Preview rows: {previewRows.length.toLocaleString()} |{" "}
                {syncMode === "symbols"
                  ? `Symbols: ${symbolCount}`
                  : `Universe: ${selectedUniverse?.latest_symbol_count ?? 0}`}
              </p>
            </div>

            {preview.error ? (
              <div className="rounded-md border border-red-500/20 bg-red-500/10 p-3 text-xs text-red-300">
                {getApiErrorMessage(preview.error, "Unable to load OHLCV preview.")}
              </div>
            ) : (
              <div className="overflow-hidden rounded-lg border">
                <div className="max-h-[460px] overflow-auto">
                  <table className="w-full text-xs">
                    <thead className="sticky top-0 bg-muted/50">
                      <tr>
                        <th className="px-3 py-2 text-left">Time</th>
                        <th className="px-3 py-2 text-left">Symbol</th>
                        <th className="px-3 py-2 text-right">Open</th>
                        <th className="px-3 py-2 text-right">High</th>
                        <th className="px-3 py-2 text-right">Low</th>
                        <th className="px-3 py-2 text-right">Close</th>
                        <th className="px-3 py-2 text-right">Volume</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(previewRows.length === 0 ? [] : previewRows).slice(0, 100).map((row, index) => (
                        <tr key={`${row.symbol}-${row.timestamp ?? row.date ?? index}`} className="border-t border-border/50">
                          <td className="px-3 py-2 font-mono">{formatPreviewTime(row.timestamp ?? row.date ?? "")}</td>
                          <td className="px-3 py-2 font-medium">{row.symbol}</td>
                          <td className="px-3 py-2 text-right font-mono">{formatNumber(row.open, 2)}</td>
                          <td className="px-3 py-2 text-right font-mono">{formatNumber(row.high, 2)}</td>
                          <td className="px-3 py-2 text-right font-mono">{formatNumber(row.low, 2)}</td>
                          <td className="px-3 py-2 text-right font-mono">{formatNumber(row.close, 2)}</td>
                          <td className="px-3 py-2 text-right font-mono">{row.volume.toLocaleString()}</td>
                        </tr>
                      ))}
                      {preview.isLoading && (
                        <tr>
                          <td colSpan={7} className="px-3 py-8 text-center text-muted-foreground">
                            Loading OHLCV preview...
                          </td>
                        </tr>
                      )}
                      {!preview.isLoading && previewRows.length === 0 && (
                        <tr>
                          <td colSpan={7} className="px-3 py-8 text-center text-muted-foreground">
                            No preview rows yet. Adjust symbols and time range, then sync or preview again.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm">Provider Sync</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid gap-3 md:grid-cols-2">
                <div>
                  <Label className="text-xs">Provider</Label>
                  <Select value={provider} onValueChange={(value: "local" | "polygon") => setProvider(value)}>
                    <SelectTrigger><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="polygon">Massive (Polygon)</SelectItem>
                      <SelectItem value="local">Local</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div>
                  <Label className="text-xs">{syncMode === "symbols" ? "Symbol count" : "Universe size"}</Label>
                  <Input readOnly value={(syncMode === "symbols" ? symbolCount : selectedUniverse?.latest_symbol_count ?? 0).toString()} />
                </div>
              </div>
              <p className={cn("text-xs", polygonConfigured ? "text-muted-foreground" : "text-yellow-300")}>
                {polygonConfigured
                  ? "Massive (Polygon) is configured and ready for intraday sync."
                  : "Massive (Polygon) is not configured in the backend environment yet."}
              </p>
              <p className="text-xs text-muted-foreground">
                Sync copies intraday data into local parquet storage, so the backtest engine and preview use the same cache.
                Use universe sync for cross-sectional strategies like the Nasdaq-100 opening scan.
              </p>
              {syncMutation.error && (
                <p className="text-xs text-red-400">{getApiErrorMessage(syncMutation.error, "Provider sync failed.")}</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm">Universe Upload</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div>
                <Label className="text-xs">Universe Name</Label>
                <Input value={universeName} onChange={(e) => setUniverseName(e.target.value)} />
              </div>
              <div>
                <Label className="text-xs">Effective Date</Label>
                <Input type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} />
              </div>
              <input
                ref={fileRef}
                type="file"
                accept=".csv"
                className="hidden"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              />
              <Button type="button" variant="outline" className="w-full" onClick={() => fileRef.current?.click()}>
                Select CSV
              </Button>
              <div className="rounded-md border border-border/60 bg-muted/10 px-3 py-2 text-xs text-muted-foreground">
                {selectedFile ? selectedFile.name : "No file selected."}
              </div>
              <Button onClick={handleUploadUniverse} disabled={!selectedFile || uploadMutation.isPending} className="w-full">
                {uploadMutation.isPending ? <RefreshCw className="mr-2 h-4 w-4 animate-spin" /> : <Upload className="mr-2 h-4 w-4" />}
                Upload Universe Snapshot
              </Button>
              {uploadMutation.error && (
                <p className="text-xs text-red-400">{getApiErrorMessage(uploadMutation.error, "Universe upload failed.")}</p>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <SummaryTile
          label="Provider sync status"
          value={providerStatus ? "Loaded" : "Unavailable"}
          tone={providerError ? "danger" : "neutral"}
          icon={providerError ? AlertCircle : CheckCircle2}
        />
        <SummaryTile
          label="Universe snapshots"
          value={(universes?.items ?? []).length.toString()}
          tone="neutral"
          icon={CheckCircle2}
        />
        <SummaryTile
          label="Preview rows"
          value={previewRows.length.toString()}
          tone="neutral"
          icon={CheckCircle2}
        />
      </div>
    </div>
  );
}

function StatusTile({
  label,
  value,
  detail,
  tone,
}: {
  label: string;
  value: string;
  detail: string;
  tone: "success" | "warning" | "neutral";
}) {
  return (
    <div className="rounded-lg border bg-muted/10 px-4 py-3">
      <div className="flex items-center justify-between">
        <p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p>
        <Badge
          variant={tone === "success" ? "default" : tone === "warning" ? "outline" : "secondary"}
          className={tone === "warning" ? "border-yellow-500/30 text-yellow-300" : ""}
        >
          {value}
        </Badge>
      </div>
      <p className="mt-2 text-sm text-foreground/90">{detail}</p>
    </div>
  );
}

function SummaryTile({
  label,
  value,
  tone,
  icon: Icon,
}: {
  label: string;
  value: string;
  tone: "neutral" | "danger";
  icon: ComponentType<{ className?: string }>;
}) {
  return (
    <Card>
      <CardContent className="flex items-center gap-3 px-4 py-3">
        <div
          className={cn(
            "rounded-full p-2",
            tone === "danger" ? "bg-red-500/10 text-red-400" : "bg-primary/10 text-primary"
          )}
        >
          <Icon className="h-4 w-4" />
        </div>
        <div>
          <p className="text-[11px] uppercase tracking-wide text-muted-foreground">{label}</p>
          <p className="text-sm font-semibold">{value}</p>
        </div>
      </CardContent>
    </Card>
  );
}

function formatPreviewTime(value: string) {
  if (!value) return "n/a";
  return value.includes("T") ? value.slice(0, 16).replace("T", " ") : value;
}
