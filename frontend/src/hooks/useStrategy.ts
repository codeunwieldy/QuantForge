"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Strategy, StrategyListItem } from "@/types/strategy";
import type { PaginatedResponse } from "@/types/api";

export function useStrategies(page = 1, pageSize = 20) {
  return useQuery<PaginatedResponse<StrategyListItem>>({
    queryKey: ["strategies", page, pageSize],
    queryFn: () => api.listStrategies(page, pageSize),
  });
}

export function useStrategy(id: string) {
  return useQuery<Strategy>({
    queryKey: ["strategy", id],
    queryFn: () => api.getStrategy(id),
    enabled: !!id,
  });
}

export function useCreateStrategy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: { name: string; description?: string; source_type: string; source_code: string }) =>
      api.createStrategy(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });
}

export function useUpdateStrategy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<{ name: string; description: string; source_code: string }> }) =>
      api.updateStrategy(id, data),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
      queryClient.invalidateQueries({ queryKey: ["strategy", variables.id] });
    },
  });
}

export function useDeleteStrategy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.deleteStrategy(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });
}

export function useCompileStrategy() {
  return useMutation({
    mutationFn: (id: string) => api.compileStrategy(id),
  });
}

export function usePreflightCompileStrategy() {
  return useMutation({
    mutationFn: (data: { source_type: string; source_code: string }) =>
      api.preflightCompileStrategy(data),
  });
}
