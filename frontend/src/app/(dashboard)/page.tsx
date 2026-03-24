"use client";

import Link from "next/link";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  LineChart,
  Layers,
  Play,
  Plus,
  Clock,
  TrendingUp,
  BarChart3,
  Zap,
} from "lucide-react";
import { useStrategies } from "@/hooks/useStrategy";
import { useBacktests } from "@/hooks/useBacktest";
import { formatDate, getStatusBgColor, cn } from "@/lib/utils";

export default function DashboardPage() {
  const {
    data: strategiesData,
    error: strategiesError,
    refetch: refetchStrategies,
  } = useStrategies(1, 5);
  const {
    data: backtestsData,
    error: backtestsError,
    refetch: refetchBacktests,
  } = useBacktests(1, 10);

  const strategies = strategiesData?.items ?? [];
  const backtests = backtestsData?.items ?? [];
  const dashboardError = strategiesError ?? backtestsError;

  const completedBacktests = backtests.filter((b: any) => b.status === "completed");
  const runningBacktests = backtests.filter((b: any) => b.status === "running");

  if (dashboardError) {
    return (
      <QueryErrorState
        title="Unable to load the dashboard"
        error={dashboardError}
        onRetry={() => Promise.all([refetchStrategies(), refetchBacktests()])}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            QuantForge backtesting platform overview
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/strategies/new">
            <Button size="sm">
              <Plus className="mr-1 h-4 w-4" />
              New Strategy
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground flex items-center gap-1">
              <Layers className="h-3.5 w-3.5" />
              Strategies
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold">{strategies.length}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground flex items-center gap-1">
              <Play className="h-3.5 w-3.5" />
              Total Backtests
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold">{backtests.length}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground flex items-center gap-1">
              <Zap className="h-3.5 w-3.5 text-blue-400" />
              Running
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-blue-400">{runningBacktests.length}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground flex items-center gap-1">
              <TrendingUp className="h-3.5 w-3.5 text-green-400" />
              Completed
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-green-400">{completedBacktests.length}</p>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm">Recent Strategies</CardTitle>
              <Link href="/strategies">
                <Button variant="ghost" size="sm" className="text-xs">
                  View All
                </Button>
              </Link>
            </div>
          </CardHeader>
          <CardContent>
            {strategies.length === 0 ? (
              <p className="text-sm text-muted-foreground py-4 text-center">
                No strategies created yet.
              </p>
            ) : (
              <div className="space-y-2">
                {strategies.slice(0, 5).map((s: any) => (
                  <Link
                    key={s.id}
                    href={`/strategies/${s.id}`}
                    className="flex items-center justify-between rounded-lg border p-3 hover:bg-muted/50 transition-colors"
                  >
                    <div className="flex items-center gap-3">
                      <LineChart className="h-4 w-4 text-primary" />
                      <div>
                        <p className="text-sm font-medium">{s.name}</p>
                        <p className="text-xs text-muted-foreground">
                          v{s.version} - {s.source_type}
                        </p>
                      </div>
                    </div>
                    <span className="text-xs text-muted-foreground">
                      {formatDate(s.updated_at)}
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="text-sm">Recent Backtests</CardTitle>
              <Link href="/backtests">
                <Button variant="ghost" size="sm" className="text-xs">
                  View All
                </Button>
              </Link>
            </div>
          </CardHeader>
          <CardContent>
            {backtests.length === 0 ? (
              <p className="text-sm text-muted-foreground py-4 text-center">
                No backtests run yet.
              </p>
            ) : (
              <div className="space-y-2">
                {backtests.slice(0, 8).map((b: any) => (
                  <Link
                    key={b.id}
                    href={`/backtests/${b.id}`}
                    className="flex items-center justify-between rounded-lg border p-3 hover:bg-muted/50 transition-colors"
                  >
                    <div className="flex items-center gap-3">
                      <BarChart3 className="h-4 w-4 text-primary" />
                      <div>
                        <p className="text-sm font-medium">
                          {b.strategy_name || b.strategy_id?.slice(0, 8)}
                        </p>
                        <p className="text-xs text-muted-foreground">{b.engine}</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge
                        variant="outline"
                        className={cn("text-xs", getStatusBgColor(b.status))}
                      >
                        {b.status}
                      </Badge>
                      <span className="text-xs text-muted-foreground flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {formatDate(b.created_at)}
                      </span>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
