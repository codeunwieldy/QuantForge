"use client";

import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import { CheckCircle2, Loader2, RefreshCw, Sparkles, X, XCircle } from "lucide-react";
import { getApiErrorHint, getApiErrorMessage } from "@/lib/api";
import { useTraceExplanation } from "@/hooks/useBacktest";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface ExplainButtonProps {
  backtestId: string;
  date: string;
  symbol: string;
  timestamp?: string;
  traceType?: string;
  action?: string;
  compact?: boolean;
}

export function ExplainButton({
  backtestId,
  date,
  symbol,
  timestamp,
  traceType,
  action,
  compact = false,
}: ExplainButtonProps) {
  const [showDrawer, setShowDrawer] = useState(false);
  const explanationQuery = useTraceExplanation(backtestId, date, symbol, timestamp, traceType, action, showDrawer);
  const explanation = explanationQuery.data;
  const explanationHint = explanationQuery.error ? getApiErrorHint(explanationQuery.error) : null;

  const [failingGates, passingGates] = useMemo(() => {
    const gateEntries = Object.entries(explanation?.gates_summary ?? {});
    return [
      gateEntries.filter(([, passed]) => !passed),
      gateEntries.filter(([, passed]) => passed),
    ];
  }, [explanation?.gates_summary]);

  return (
    <>
      <Button
        variant="ghost"
        size={compact ? "icon" : "sm"}
        onClick={() => setShowDrawer(true)}
        disabled={explanationQuery.isFetching && !explanation}
        className={cn(compact && "h-7 w-7")}
      >
        {explanationQuery.isFetching && !explanation ? (
          <Loader2 className={cn("h-3.5 w-3.5 animate-spin", !compact && "mr-1")} />
        ) : (
          <Sparkles className={cn("h-3.5 w-3.5", !compact && "mr-1")} />
        )}
        {!compact && "Explain"}
      </Button>

      {showDrawer && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="absolute inset-0 bg-black/40" onClick={() => setShowDrawer(false)} />
          <div className="relative w-full max-w-xl overflow-y-auto border-l bg-card shadow-xl animate-in slide-in-from-right">
            <div className="sticky top-0 z-10 flex items-center justify-between border-b bg-card/95 px-4 py-3 backdrop-blur">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-primary" />
                <div>
                  <h3 className="text-sm font-semibold">AI Explanation</h3>
                  <p className="text-xs text-muted-foreground">
                    Reused per trace to avoid paying for the same explanation twice.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-7 w-7"
                  onClick={() => explanationQuery.refetch()}
                  disabled={explanationQuery.isFetching}
                  title="Refresh explanation"
                >
                  <RefreshCw className={cn("h-3.5 w-3.5", explanationQuery.isFetching && "animate-spin")} />
                </Button>
                <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => setShowDrawer(false)}>
                  <X className="h-4 w-4" />
                </Button>
              </div>
            </div>

            <div className="space-y-4 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="secondary">{symbol}</Badge>
                <Badge variant="outline">{date}</Badge>
                {timestamp && (
                  <Badge variant="outline" className="font-mono">
                    {timestamp.replace("T", " ").slice(11, 16)}
                  </Badge>
                )}
                {explanation?.action && (
                  <Badge
                    className={cn(
                      explanation.action === "buy" || explanation.action === "long"
                        ? "bg-green-500/10 text-green-400"
                        : explanation.action === "sell" || explanation.action === "short"
                        ? "bg-red-500/10 text-red-400"
                        : "bg-yellow-500/10 text-yellow-400"
                    )}
                  >
                    {explanation.action.toUpperCase()}
                  </Badge>
                )}
                {explanation && (
                  <Badge variant={explanation.cached ? "info" : "secondary"}>
                    {explanation.cached ? "Backend cache" : "Fresh"}
                  </Badge>
                )}
              </div>

              {explanationQuery.isFetching && !explanation && (
                <div className="flex flex-col items-center justify-center gap-3 py-12">
                  <Loader2 className="h-8 w-8 animate-spin text-primary" />
                  <p className="text-sm text-muted-foreground">Analyzing decision trace with AI...</p>
                </div>
              )}

              {explanationQuery.isError && !explanation && (
                <Card className="border-red-500/20">
                  <CardContent className="space-y-3 pt-4">
                    <p className="text-sm text-red-400">
                      {getApiErrorMessage(explanationQuery.error, "Failed to generate explanation.")}
                    </p>
                    {explanationHint && (
                      <p className="text-xs text-muted-foreground">{explanationHint}</p>
                    )}
                    <Button variant="outline" size="sm" onClick={() => explanationQuery.refetch()}>
                      Retry
                    </Button>
                  </CardContent>
                </Card>
              )}

              {explanation && (
                <>
                  <Card className="border-border/60">
                    <CardHeader className="pb-2">
                      <CardTitle className="text-xs text-muted-foreground">Decision Drivers</CardTitle>
                    </CardHeader>
                    <CardContent className="grid gap-4 md:grid-cols-2">
                      <div className="space-y-2">
                        <p className="text-xs font-semibold text-foreground/80">Blocking / failed gates</p>
                        <div className="space-y-1.5">
                          {failingGates.length > 0 ? (
                            failingGates.map(([gate]) => (
                              <div key={gate} className="flex items-center gap-2 text-xs text-red-300">
                                <XCircle className="h-3.5 w-3.5 shrink-0 text-red-400" />
                                <span>{gate.replace(/_/g, " ")}</span>
                              </div>
                            ))
                          ) : (
                            <p className="text-xs text-muted-foreground">No failed gates on this trace.</p>
                          )}
                        </div>
                      </div>

                      <div className="space-y-2">
                        <p className="text-xs font-semibold text-foreground/80">Checks that passed</p>
                        <div className="space-y-1.5">
                          {passingGates.length > 0 ? (
                            passingGates.map(([gate]) => (
                              <div key={gate} className="flex items-center gap-2 text-xs text-green-300">
                                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-green-400" />
                                <span>{gate.replace(/_/g, " ")}</span>
                              </div>
                            ))
                          ) : (
                            <p className="text-xs text-muted-foreground">No passing gates were recorded.</p>
                          )}
                        </div>
                      </div>
                    </CardContent>
                  </Card>

                  <Card className="border-border/60">
                    <CardHeader className="pb-2">
                      <CardTitle className="text-xs text-muted-foreground">Research Note</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <div className="space-y-3 text-sm leading-6">
                        <ReactMarkdown
                          components={{
                            h2: ({ children }) => (
                              <h4 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                                {children}
                              </h4>
                            ),
                            p: ({ children }) => (
                              <p className="text-sm leading-6 text-foreground/90">{children}</p>
                            ),
                            ul: ({ children }) => (
                              <ul className="list-disc space-y-2 pl-5 marker:text-primary">{children}</ul>
                            ),
                            li: ({ children }) => (
                              <li className="text-sm leading-6 text-foreground/90">{children}</li>
                            ),
                            strong: ({ children }) => (
                              <strong className="font-semibold text-foreground">{children}</strong>
                            ),
                            code: ({ children }) => (
                              <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[0.85em]">
                                {children}
                              </code>
                            ),
                          }}
                        >
                          {normalizeExplanationMarkdown(explanation.explanation)}
                        </ReactMarkdown>
                      </div>
                    </CardContent>
                  </Card>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function normalizeExplanationMarkdown(value: string): string {
  return value
    .replace(/\r\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}
