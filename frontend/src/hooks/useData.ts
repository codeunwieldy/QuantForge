"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  OhlcvResponse,
  ProviderStatusResponse,
  ProviderSyncRequest,
  ProviderSyncResult,
  SymbolListResponse,
  UniverseListResponse,
  UniverseUploadResult,
} from "@/types/api";

export function useSymbols() {
  return useQuery<SymbolListResponse>({
    queryKey: ["symbols"],
    queryFn: () => api.listSymbols(),
  });
}

export function useProviderStatus() {
  return useQuery<ProviderStatusResponse>({
    queryKey: ["provider-status"],
    queryFn: () => api.getProviderStatus(),
  });
}

export function useUniverses() {
  return useQuery<UniverseListResponse>({
    queryKey: ["universes"],
    queryFn: () => api.listUniverses(),
  });
}

export function useOhlcvPreview(options: {
  symbols: string;
  frequency: "1d" | "5m";
  start_date?: string;
  end_date?: string;
  start_datetime?: string;
  end_datetime?: string;
}) {
  const hasSymbols = options.symbols.trim().length > 0;
  const hasRange =
    options.frequency === "5m"
      ? !!options.start_datetime && !!options.end_datetime
      : !!options.start_date && !!options.end_date;

  return useQuery<OhlcvResponse>({
    queryKey: ["ohlcv-preview", options],
    queryFn: () => api.getOhlcv(options),
    enabled: hasSymbols && hasRange,
  });
}

export function useSyncProviderData() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ProviderSyncRequest) => api.syncProviderData(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["provider-status"] });
      queryClient.invalidateQueries({ queryKey: ["symbols"] });
      queryClient.invalidateQueries({ queryKey: ["ohlcv-preview"] });
    },
  });
}

export function useUploadUniverseCsv() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: { universe_name: string; effective_date?: string; file: File }) =>
      api.uploadUniverseCsv(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["universes"] });
    },
  });
}

export type { ProviderSyncResult, UniverseUploadResult };
