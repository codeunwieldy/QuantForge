"use client";

import { useRouter } from "next/navigation";
import { useParams } from "next/navigation";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ArrowLeft, Clock, Cpu } from "lucide-react";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { BacktestActionButtons } from "@/components/backtest/BacktestActionButtons";
import { BacktestResultsView } from "@/components/backtest/BacktestResults";
import { BacktestProgress } from "@/components/backtest/BacktestProgress";
import { useBacktest } from "@/hooks/useBacktest";
import { formatDate, getStatusBgColor, cn } from "@/lib/utils";

export default function BacktestDetailPage() {
  const router = useRouter();
  const params = useParams();
  const id = params.id as string;
  const { data: backtest, isLoading, error, refetch } = useBacktest(id);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        Loading backtest...
      </div>
    );
  }

  if (error) {
    return (
      <QueryErrorState
        title="Unable to load backtest"
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

  if (!backtest) {
    return (
      <div className="flex flex-col items-center justify-center py-12">
        <p className="text-lg text-muted-foreground">Backtest not found</p>
        <Link href="/backtests">
          <Button variant="ghost" className="mt-2">
            <ArrowLeft className="mr-1 h-4 w-4" /> Back to backtests
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Link href="/backtests">
            <Button variant="ghost" size="icon" className="h-8 w-8">
              <ArrowLeft className="h-4 w-4" />
            </Button>
          </Link>
          <div>
            <h1 className="text-2xl font-bold">Backtest Results</h1>
            <p className="text-xs text-muted-foreground font-mono">{backtest.id}</p>
          </div>
        </div>
        <BacktestActionButtons
          backtest={backtest}
          onDeleted={() => router.push("/backtests")}
        />
      </div>

      <div className="flex items-center gap-3 text-sm">
        <Badge
          variant="outline"
          className={cn("text-xs", getStatusBgColor(backtest.status))}
        >
          {backtest.status}
        </Badge>
        <Badge variant="secondary" className="text-xs">
          <Cpu className="mr-1 h-3 w-3" />
          {backtest.engine}
        </Badge>
        <span className="text-xs text-muted-foreground flex items-center gap-1">
          <Clock className="h-3 w-3" />
          Started {backtest.started_at ? formatDate(backtest.started_at) : formatDate(backtest.created_at)}
        </span>
        {backtest.completed_at && (
          <span className="text-xs text-muted-foreground">
            Completed {formatDate(backtest.completed_at)}
          </span>
        )}
      </div>

      {(backtest.status === "running" || backtest.status === "pending" || backtest.status === "cancelling") && (
        <BacktestProgress
          backtestId={backtest.id}
          onComplete={() => refetch()}
        />
      )}

      {backtest.status === "completed" && (
        <BacktestResultsView backtest={backtest} />
      )}

      {backtest.status === "failed" && (
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <p className="text-lg text-red-400">Backtest Failed</p>
          <p className="text-sm text-muted-foreground mt-1">
            {backtest.error_message || "An unexpected error occurred during the backtest."}
          </p>
        </div>
      )}

      {backtest.status === "cancelled" && (
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <p className="text-lg text-orange-300">Backtest Cancelled</p>
          <p className="text-sm text-muted-foreground mt-1">
            {backtest.error_message || "This run was cancelled before results were finalized."}
          </p>
        </div>
      )}
    </div>
  );
}
