"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Edit,
  Play,
  Code2,
  Clock,
  Trash2,
  Copy,
  ArrowLeft,
} from "lucide-react";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { BacktestActionButtons } from "@/components/backtest/BacktestActionButtons";
import { BacktestConfigForm } from "@/components/backtest/BacktestConfig";
import { BacktestProgress } from "@/components/backtest/BacktestProgress";
import { useStrategy, useDeleteStrategy, useCompileStrategy } from "@/hooks/useStrategy";
import { useBacktests, useRunBacktest } from "@/hooks/useBacktest";
import { formatDate, getStatusBgColor, cn } from "@/lib/utils";

export default function StrategyDetailPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;
  const { data: strategy, isLoading, error, refetch } = useStrategy(id);
  const {
    data: backtestsData,
    error: backtestsError,
    refetch: refetchBacktests,
  } = useBacktests(1, 20, id);
  const deleteMutation = useDeleteStrategy();
  const runBacktest = useRunBacktest();
  const compileMutation = useCompileStrategy();
  const [runningBacktestId, setRunningBacktestId] = useState<string | null>(null);

  const backtests = backtestsData?.items ?? [];

  const handleDelete = async () => {
    if (confirm("Are you sure you want to delete this strategy?")) {
      await deleteMutation.mutateAsync(id);
      router.push("/strategies");
    }
  };

  const handleRunBacktest = async (data: {
    strategy_id: string;
    engine: string;
    config: unknown;
  }) => {
    try {
      const result = await runBacktest.mutateAsync(data);
      setRunningBacktestId(result.id);
    } catch (err) {
      console.error("Failed to run backtest:", err);
    }
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        Loading strategy...
      </div>
    );
  }

  if (error) {
    return (
      <QueryErrorState
        title="Unable to load strategy"
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

  if (!strategy) {
    return (
      <div className="flex flex-col items-center justify-center py-12">
        <p className="text-lg text-muted-foreground">Strategy not found</p>
        <Link href="/strategies">
          <Button variant="ghost" className="mt-2">
            <ArrowLeft className="mr-1 h-4 w-4" /> Back to strategies
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Link href="/strategies">
            <Button variant="ghost" size="icon" className="h-8 w-8">
              <ArrowLeft className="h-4 w-4" />
            </Button>
          </Link>
          <div>
            <h1 className="text-2xl font-bold">{strategy.name}</h1>
            {strategy.description && (
              <p className="text-sm text-muted-foreground mt-0.5">
                {strategy.description}
              </p>
            )}
          </div>
        </div>
        <div className="flex gap-2">
          <Link href={`/strategies/${id}/edit`}>
            <Button variant="outline" size="sm">
              <Edit className="mr-1 h-3.5 w-3.5" /> Edit
            </Button>
          </Link>
          <Button
            variant="outline"
            size="sm"
            onClick={() => compileMutation.mutate(id)}
            disabled={compileMutation.isPending}
          >
            <Play className="mr-1 h-3.5 w-3.5" /> Compile
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="text-destructive"
            onClick={handleDelete}
          >
            <Trash2 className="mr-1 h-3.5 w-3.5" /> Delete
          </Button>
        </div>
      </div>

      <div className="flex items-center gap-3 text-sm text-muted-foreground">
        <Badge variant="secondary">
          <Code2 className="mr-1 h-3 w-3" />
          {strategy.source_type}
        </Badge>
        <span>v{strategy.version}</span>
        <span className="flex items-center gap-1">
          <Clock className="h-3 w-3" />
          Updated {formatDate(strategy.updated_at)}
        </span>
      </div>

      <Tabs defaultValue="backtest">
        <TabsList>
          <TabsTrigger value="backtest" className="text-xs">Run Backtest</TabsTrigger>
          <TabsTrigger value="code" className="text-xs">Source Code</TabsTrigger>
          <TabsTrigger value="history" className="text-xs">
            History ({backtests.length})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="backtest" className="space-y-4">
          {runningBacktestId && (
            <BacktestProgress
              backtestId={runningBacktestId}
              onComplete={() => {
                router.push(`/backtests/${runningBacktestId}`);
              }}
            />
          )}
          <BacktestConfigForm
            strategyId={id}
            strategy={{
              source_code: strategy.source_code,
              compiled_ir: strategy.compiled_ir,
            }}
            onSubmit={handleRunBacktest}
            loading={runBacktest.isPending}
          />
        </TabsContent>

        <TabsContent value="code">
          <Card>
            <CardContent className="pt-4">
              <pre className="rounded-lg bg-muted p-4 text-sm font-mono overflow-auto max-h-[600px] whitespace-pre-wrap">
                {strategy.source_code}
              </pre>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="history">
          {backtestsError ? (
            <QueryErrorState
              title="Unable to load backtest history"
              error={backtestsError}
              onRetry={() => refetchBacktests()}
            />
          ) : backtests.length === 0 ? (
            <div className="flex items-center justify-center py-8 text-sm text-muted-foreground">
              No backtests run for this strategy yet.
            </div>
          ) : (
            <div className="space-y-2">
              {backtests.map((bt: any) => (
                <Card key={bt.id} className="hover:bg-muted/30 transition-colors">
                  <CardContent className="py-3">
                    <div className="flex items-center justify-between gap-4">
                      <Link href={`/backtests/${bt.id}`} className="min-w-0 flex-1">
                        <div className="flex items-center gap-3">
                          <Badge
                            variant="outline"
                            className={cn("text-xs", getStatusBgColor(bt.status))}
                          >
                            {bt.status}
                          </Badge>
                          <span className="text-sm font-medium">{bt.engine}</span>
                          {(bt.status === "running" || bt.status === "pending" || bt.status === "cancelling") && (
                            <span className="text-xs text-muted-foreground">
                              {Math.round((bt.progress ?? 0) * 100)}%
                            </span>
                          )}
                        </div>
                      </Link>
                      <div className="flex items-center gap-3">
                        <span className="text-xs text-muted-foreground">
                          {formatDate(bt.created_at)}
                        </span>
                        <BacktestActionButtons backtest={bt} compact onDeleted={() => refetchBacktests()} />
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
