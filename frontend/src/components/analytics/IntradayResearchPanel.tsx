"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn, formatCurrency, formatNumber, formatPercent } from "@/lib/utils";
import type { IntradayResearch } from "@/types/backtest";

interface IntradayResearchPanelProps {
  research?: IntradayResearch;
}

export function IntradayResearchPanel({ research }: IntradayResearchPanelProps) {
  const sessionDates = research?.candidate_days.map((day) => day.session_date) ?? [];
  const [selectedSession, setSelectedSession] = useState(sessionDates[0] ?? "");

  useEffect(() => {
    if (!selectedSession && sessionDates.length > 0) {
      setSelectedSession(sessionDates[0]);
    }
  }, [selectedSession, sessionDates]);

  const selectedDay = research?.candidate_days.find((day) => day.session_date === selectedSession);
  const replayEvents = useMemo(() => {
    return (research?.replay_events ?? [])
      .filter((event) => event.session_date === selectedSession)
      .map((event, index) => ({
        ...event,
        index,
        timeLabel: event.timestamp ? event.timestamp.slice(11, 16) : "n/a",
      }));
  }, [research, selectedSession]);

  if (!research) {
    return null;
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <ResearchMetric label="Candidates" value={String(research.summary.candidate_count)} />
        <ResearchMetric label="Selected" value={String(research.summary.selected_count)} />
        <ResearchMetric label="Selection Rate" value={formatPercent(research.summary.selection_rate)} />
        <ResearchMetric label="First Target Hit" value={formatPercent(research.summary.first_target_hit_rate)} />
        <ResearchMetric label="Full Target Hit" value={formatPercent(research.summary.full_target_hit_rate)} />
        <ResearchMetric label="Stop Rate" value={formatPercent(research.summary.stop_rate)} />
        <ResearchMetric label="Session Close" value={formatPercent(research.summary.session_close_rate)} />
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.2fr_0.8fr]">
        <Card>
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between gap-3">
              <CardTitle className="text-sm">Candidate Funnel</CardTitle>
              <Select value={selectedSession} onValueChange={setSelectedSession}>
                <SelectTrigger className="h-8 w-[160px] text-xs">
                  <SelectValue placeholder="Select a session" />
                </SelectTrigger>
                <SelectContent>
                  {sessionDates.map((sessionDate) => (
                    <SelectItem key={sessionDate} value={sessionDate}>
                      {sessionDate}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </CardHeader>
          <CardContent>
            <div className="overflow-hidden rounded-lg border">
              <table className="w-full">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Rank</th>
                    <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Symbol</th>
                    <th className="px-3 py-2 text-right text-xs font-medium text-muted-foreground">Gap</th>
                    <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Outcome</th>
                    <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Blocking Gate</th>
                  </tr>
                </thead>
                <tbody>
                  {(selectedDay?.candidates ?? []).map((candidate) => {
                    const failedGate = candidate.gates.find((gate) => !gate.passed);
                    const passedCount = candidate.gates.filter((gate) => gate.passed).length;
                    return (
                      <tr key={`${candidate.symbol}-${candidate.timestamp}`} className="border-t border-border/50">
                        <td className="px-3 py-2 text-xs font-mono">{candidate.rank ?? "-"}</td>
                        <td className="px-3 py-2 text-xs font-semibold">{candidate.symbol}</td>
                        <td className="px-3 py-2 text-right text-xs font-mono">
                          {candidate.gap_pct == null ? "n/a" : formatPercent(candidate.gap_pct)}
                        </td>
                        <td className="px-3 py-2 text-xs">
                          <Badge variant={candidate.planned_action === "buy" ? "default" : "outline"}>
                            {candidate.planned_action}
                          </Badge>
                          <p className="mt-1 text-[11px] text-muted-foreground">
                            {passedCount}/{candidate.gates.length} gates
                          </p>
                        </td>
                        <td className="px-3 py-2 text-xs text-muted-foreground">
                          {failedGate?.name ?? "selected"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Replay Markers</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="h-[240px]">
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" className="stroke-border/50" />
                  <XAxis dataKey="timeLabel" tick={{ fontSize: 11 }} />
                  <YAxis dataKey="price" tick={{ fontSize: 11 }} domain={["dataMin - 0.5", "dataMax + 0.5"]} />
                  <Tooltip content={<ReplayTooltip />} />
                  <Scatter data={replayEvents} fill="#0f766e" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>

            <div className="space-y-2">
              {replayEvents.length === 0 ? (
                <p className="text-xs text-muted-foreground">No replay events for this session yet.</p>
              ) : (
                replayEvents.map((event) => (
                  <div key={`${event.symbol}-${event.timestamp}-${event.event_type}`} className="flex items-center justify-between rounded-md border px-3 py-2 text-xs">
                    <div>
                      <p className="font-medium">{event.symbol}</p>
                      <p className="text-muted-foreground">{event.timeLabel} | {event.event_type}</p>
                    </div>
                    <div className="text-right font-mono">
                      <p>{event.price == null ? "n/a" : formatNumber(event.price, 2)}</p>
                      <p className="text-muted-foreground">{event.quantity ?? 0} sh</p>
                    </div>
                  </div>
                ))
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Expectancy by Weekday</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {research.summary.expectancy_by_weekday.map((row) => (
              <div key={row.weekday} className="flex items-center justify-between rounded-md border px-3 py-2 text-xs">
                <span>{row.weekday}</span>
                <span className="font-mono">{formatCurrency(row.expectancy)} ({row.count})</span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Expectancy by Regime</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {research.summary.expectancy_by_regime.map((row) => (
              <div key={row.regime} className="flex items-center justify-between rounded-md border px-3 py-2 text-xs">
                <span>{row.regime}</span>
                <span className="font-mono">{formatCurrency(row.expectancy)} ({row.count})</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      {research.universe_bias_flags && Object.keys(research.universe_bias_flags).length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Universe Flags</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {Object.entries(research.universe_bias_flags).map(([flag, value]) => (
              <Badge key={flag} variant={value ? "default" : "outline"} className={cn(!value && "text-muted-foreground")}>
                {flag.replace(/_/g, " ")}: {value ? "yes" : "no"}
              </Badge>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function ResearchMetric({ label, value }: { label: string; value: string }) {
  return (
    <Card>
      <CardContent className="px-4 py-3">
        <p className="text-[11px] uppercase tracking-wide text-muted-foreground">{label}</p>
        <p className="mt-1 text-lg font-semibold">{value}</p>
      </CardContent>
    </Card>
  );
}

function ReplayTooltip({ active, payload }: any) {
  if (!active || !payload?.length) {
    return null;
  }
  const item = payload[0]?.payload;
  if (!item) {
    return null;
  }
  return (
    <div className="rounded-md border bg-background px-3 py-2 text-xs shadow-md">
      <p className="font-medium">{item.symbol}</p>
      <p>{item.timeLabel} | {item.event_type}</p>
      <p>Price: {item.price == null ? "n/a" : formatNumber(item.price, 2)}</p>
      <p>Qty: {item.quantity ?? 0}</p>
    </div>
  );
}
