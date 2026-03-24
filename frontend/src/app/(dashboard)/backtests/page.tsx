"use client";

import { useState } from "react";
import Link from "next/link";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { BacktestActionButtons } from "@/components/backtest/BacktestActionButtons";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ChevronLeft, ChevronRight, Clock, BarChart3 } from "lucide-react";
import { useBacktests } from "@/hooks/useBacktest";
import { formatDate, getStatusBgColor, cn } from "@/lib/utils";

export default function BacktestsPage() {
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const { data, isLoading, error, refetch } = useBacktests(page, 20, undefined, statusFilter || undefined);

  const backtests = data?.items ?? [];
  const totalPages = data?.total_pages ?? 1;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Backtests</h1>
          <p className="text-sm text-muted-foreground">
            View and manage all backtest runs
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <Select
          value={statusFilter || "all"}
          onValueChange={(v) => {
            setStatusFilter(v === "all" ? "" : v);
            setPage(1);
          }}
        >
          <SelectTrigger className="w-36">
            <SelectValue placeholder="All statuses" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Statuses</SelectItem>
            <SelectItem value="completed">Completed</SelectItem>
            <SelectItem value="running">Running</SelectItem>
            <SelectItem value="cancelling">Cancelling</SelectItem>
            <SelectItem value="pending">Pending</SelectItem>
            <SelectItem value="cancelled">Cancelled</SelectItem>
            <SelectItem value="failed">Failed</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
          Loading backtests...
        </div>
      ) : error ? (
        <QueryErrorState
          title="Unable to load backtests"
          error={error}
          onRetry={() => refetch()}
        />
      ) : backtests.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <BarChart3 className="h-10 w-10 text-muted-foreground mb-3" />
          <p className="text-lg text-muted-foreground">No backtests found</p>
          <p className="text-sm text-muted-foreground mt-1">
            Run a backtest from a strategy page to get started.
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          {backtests.map((bt: any) => (
            <Card key={bt.id} className="hover:bg-muted/30 transition-colors">
              <CardContent className="py-3">
                <div className="flex items-center justify-between gap-4">
                  <Link href={`/backtests/${bt.id}`} className="min-w-0 flex-1">
                    <div className="flex items-center gap-4">
                      <Badge
                        variant="outline"
                        className={cn("text-xs", getStatusBgColor(bt.status))}
                      >
                        {bt.status}
                      </Badge>
                      <div>
                        <p className="text-sm font-medium">
                          {bt.strategy_name || `Strategy ${bt.strategy_id?.slice(0, 8)}`}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          Engine: {bt.engine} | ID: {bt.id.slice(0, 8)}
                        </p>
                      </div>
                    </div>
                  </Link>
                  <div className="flex items-center gap-3">
                    <div className="flex items-center gap-3">
                      {(bt.status === "running" || bt.status === "cancelling") && (
                        <Badge variant="secondary" className="text-xs">
                          {Math.round((bt.progress ?? 0) * 100)}%
                        </Badge>
                      )}
                      <span className="text-xs text-muted-foreground flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {formatDate(bt.created_at)}
                      </span>
                    </div>
                    <BacktestActionButtons backtest={bt} compact />
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between">
          <p className="text-xs text-muted-foreground">Page {page} of {totalPages}</p>
          <div className="flex gap-1">
            <Button
              variant="outline"
              size="icon"
              className="h-8 w-8"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <Button
              variant="outline"
              size="icon"
              className="h-8 w-8"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
