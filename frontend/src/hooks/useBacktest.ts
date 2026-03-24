"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  Backtest,
  BacktestResults,
  ExplanationResponse,
  IntradayResearch,
  RobustnessAnalysis,
  TradeDetailResponse,
  TradeRecord,
} from "@/types/backtest";
import type { PaginatedResponse } from "@/types/api";

export function useBacktests(page = 1, pageSize = 20, strategyId?: string, status?: string) {
  return useQuery({
    queryKey: ["backtests", page, pageSize, strategyId, status],
    queryFn: () => api.listBacktests(page, pageSize, strategyId, status),
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      return items.some((item: Backtest) => ["running", "pending", "cancelling"].includes(item.status)) ? 3000 : false;
    },
  });
}

export function useBacktest(id: string) {
  return useQuery<Backtest>({
    queryKey: ["backtest", id],
    queryFn: () => api.getBacktest(id),
    enabled: !!id,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "running" || status === "pending" || status === "cancelling" ? 3000 : false;
    },
  });
}

export function useBacktestResults(id: string) {
  return useQuery<BacktestResults>({
    queryKey: ["backtest-results", id],
    queryFn: () => api.getBacktestResults(id),
    enabled: !!id,
  });
}

export function useBacktestTrades(id: string, page = 1) {
  return useQuery({
    queryKey: ["backtest-trades", id, page],
    queryFn: () => api.getBacktestTrades(id, page),
    enabled: !!id,
  });
}

export function useBacktestTrade(id: string, tradeId: string) {
  return useQuery<TradeRecord>({
    queryKey: ["backtest-trade", id, tradeId],
    queryFn: () => api.getBacktestTrade(id, tradeId),
    enabled: !!id && !!tradeId,
  });
}

export function useBacktestTradeDetail(id: string, tradeId: string) {
  return useQuery<TradeDetailResponse>({
    queryKey: ["backtest-trade-detail", id, tradeId],
    queryFn: () => api.getBacktestTradeDetail(id, tradeId),
    enabled: !!id && !!tradeId,
  });
}

export function useBacktestTraces(id: string, filters?: Record<string, string>) {
  return useInfiniteQuery<PaginatedResponse<any>, Error, PaginatedResponse<any>, readonly unknown[], number>({
    queryKey: ["backtest-traces", id, filters],
    queryFn: ({ pageParam = 1 }) => api.getBacktestTraces(id, pageParam, 50, filters),
    initialPageParam: 1,
    getNextPageParam: (lastPage) =>
      lastPage.page < lastPage.total_pages ? lastPage.page + 1 : undefined,
    enabled: !!id,
  });
}

export function useRunBacktest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: { strategy_id: string; engine: string; config: unknown }) =>
      api.runBacktest(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["backtests"] });
    },
  });
}

export function useCancelBacktest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.cancelBacktest(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: ["backtest", id] });
      queryClient.invalidateQueries({ queryKey: ["backtests"] });
    },
  });
}

export function useDeleteBacktest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.deleteBacktest(id),
    onSuccess: (_, id) => {
      queryClient.removeQueries({ queryKey: ["backtest", id] });
      queryClient.invalidateQueries({ queryKey: ["backtests"] });
    },
  });
}

export function useTraceExplanation(
  backtestId: string,
  date: string,
  symbol: string,
  timestamp?: string,
  traceType?: string,
  action?: string,
  enabled = false
) {
  return useQuery<ExplanationResponse>({
    queryKey: ["trace-explanation", backtestId, date, symbol, timestamp, traceType, action],
    queryFn: () => api.explainTrace(backtestId, date, symbol, {
      timestamp,
      trace_type: traceType,
      action,
    }),
    enabled: enabled && !!backtestId && !!date && !!symbol,
    staleTime: Infinity,
    gcTime: 7 * 24 * 60 * 60 * 1000,
    retry: false,
  });
}

export const useExplainTrace = useTraceExplanation;

export function useTearsheet(backtestId: string) {
  return useQuery({
    queryKey: ["tearsheet", backtestId],
    queryFn: () => api.getTearsheet(backtestId),
    enabled: !!backtestId,
  });
}

export function useRobustness(backtestId: string) {
  return useQuery<RobustnessAnalysis>({
    queryKey: ["robustness", backtestId],
    queryFn: () => api.getRobustness(backtestId),
    enabled: !!backtestId,
  });
}

export function useIntradayResearch(backtestId: string, enabled = true) {
  return useQuery<IntradayResearch>({
    queryKey: ["intraday-research", backtestId],
    queryFn: () => api.getIntradayResearch(backtestId),
    enabled: enabled && !!backtestId,
  });
}
