"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { TradeAnalysisChart } from "@/components/backtest/TradeAnalysisChart";
import { Button } from "@/components/ui/button";
import { useBacktestTradeDetail } from "@/hooks/useBacktest";

export default function TradeDetailPage() {
  const params = useParams();
  const backtestId = params.id as string;
  const tradeId = params.tradeId as string;
  const { data, isLoading, error, refetch } = useBacktestTradeDetail(backtestId, tradeId);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        Loading trade detail...
      </div>
    );
  }

  if (error) {
    return (
      <QueryErrorState
        title="Unable to load trade detail"
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

  if (!data) {
    return (
      <div className="flex flex-col items-center justify-center py-12">
        <p className="text-lg text-muted-foreground">Trade not found</p>
        <Link href={`/backtests/${backtestId}`}>
          <Button variant="ghost" className="mt-2">
            <ArrowLeft className="mr-1 h-4 w-4" /> Back to backtest
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Link href={`/backtests/${backtestId}`}>
          <Button variant="ghost" size="icon" className="h-8 w-8">
            <ArrowLeft className="h-4 w-4" />
          </Button>
        </Link>
        <div>
          <h1 className="text-2xl font-bold">{data.trade.symbol} Trade Detail</h1>
          <p className="text-xs text-muted-foreground font-mono">
            Backtest {backtestId} / Trade {data.trade.trade_id}
          </p>
        </div>
      </div>

      <TradeAnalysisChart detail={data} />
    </div>
  );
}
