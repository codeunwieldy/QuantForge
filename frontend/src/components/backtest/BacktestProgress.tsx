"use client";

import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Progress } from "@/components/ui/progress";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Loader2, CheckCircle2, XCircle, Clock } from "lucide-react";
import { useBacktestProgress } from "@/hooks/useWebSocket";
import { formatCurrency } from "@/lib/utils";

interface BacktestProgressProps {
  backtestId: string;
  onComplete?: () => void;
}

export function BacktestProgress({ backtestId, onComplete }: BacktestProgressProps) {
  const { progress, status, message, resultsSummary } = useBacktestProgress(backtestId);
  const queryClient = useQueryClient();

  useEffect(() => {
    if (status === "completed") {
      queryClient.invalidateQueries({ queryKey: ["backtest", backtestId] });
      queryClient.invalidateQueries({ queryKey: ["backtests"] });
      queryClient.invalidateQueries({ queryKey: ["backtest-results", backtestId] });
      onComplete?.();
    }
  }, [status, backtestId, queryClient, onComplete]);

  const progressPct = Math.round(progress * 100);

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm flex items-center gap-2">
            {status === "running" && (
              <>
                <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
                Running Backtest
              </>
            )}
            {status === "cancelling" && (
              <>
                <Loader2 className="h-4 w-4 animate-spin text-orange-400" />
                Cancelling Backtest
              </>
            )}
            {status === "completed" && (
              <>
                <CheckCircle2 className="h-4 w-4 text-green-400" />
                Backtest Complete
              </>
            )}
            {status === "cancelled" && (
              <>
                <Clock className="h-4 w-4 text-orange-400" />
                Backtest Cancelled
              </>
            )}
            {status === "error" && (
              <>
                <XCircle className="h-4 w-4 text-red-400" />
                Backtest Failed
              </>
            )}
            {status === "idle" && (
              <>
                <Clock className="h-4 w-4 text-yellow-400" />
                Waiting...
              </>
            )}
          </CardTitle>
          <Badge variant="secondary" className="text-xs">
            {progressPct}%
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <Progress value={progressPct} />

        {message && (
          <p className="text-xs text-muted-foreground">{message}</p>
        )}

        {status === "completed" && resultsSummary && (
          <div className="grid grid-cols-4 gap-3 pt-2">
            <div className="text-center">
              <p className="text-xs text-muted-foreground">Total Return</p>
              <p className="text-sm font-semibold text-green-400">
                {resultsSummary.total_return != null
                  ? `${(resultsSummary.total_return * 100).toFixed(2)}%`
                  : "N/A"}
              </p>
            </div>
            <div className="text-center">
              <p className="text-xs text-muted-foreground">Sharpe</p>
              <p className="text-sm font-semibold">
                {resultsSummary.sharpe != null
                  ? resultsSummary.sharpe.toFixed(2)
                  : "N/A"}
              </p>
            </div>
            <div className="text-center">
              <p className="text-xs text-muted-foreground">Max DD</p>
              <p className="text-sm font-semibold text-red-400">
                {resultsSummary.max_drawdown != null
                  ? `${(resultsSummary.max_drawdown * 100).toFixed(2)}%`
                  : "N/A"}
              </p>
            </div>
            <div className="text-center">
              <p className="text-xs text-muted-foreground">Trades</p>
              <p className="text-sm font-semibold">
                {resultsSummary.n_trades ?? "N/A"}
              </p>
            </div>
          </div>
        )}

        {status === "error" && (
          <p className="text-xs text-red-400">{message || "An unexpected error occurred."}</p>
        )}

        {status === "cancelled" && (
          <p className="text-xs text-orange-300">{message || "This backtest was cancelled before completion."}</p>
        )}
      </CardContent>
    </Card>
  );
}
