"use client";

import { useState } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Plus, Search } from "lucide-react";
import { QueryErrorState } from "@/components/common/QueryErrorState";
import { StrategyList } from "@/components/strategy/StrategyList";
import { useStrategies, useDeleteStrategy } from "@/hooks/useStrategy";
import { api } from "@/lib/api";
import { useQueryClient } from "@tanstack/react-query";

export default function StrategiesPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const { data, isLoading, error, refetch } = useStrategies(page, 20);
  const deleteMutation = useDeleteStrategy();
  const queryClient = useQueryClient();

  const strategies = data?.items ?? [];
  const filteredStrategies = search
    ? strategies.filter((s: any) =>
        s.name.toLowerCase().includes(search.toLowerCase())
      )
    : strategies;

  const handleDelete = async (id: string) => {
    if (confirm("Are you sure you want to delete this strategy?")) {
      deleteMutation.mutate(id);
    }
  };

  const handleClone = async (id: string) => {
    try {
      const strategy = strategies.find((s: any) => s.id === id);
      await api.cloneStrategy(id, `${strategy?.name || "Strategy"} (Copy)`);
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    } catch (err) {
      console.error("Failed to clone strategy:", err);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Strategies</h1>
          <p className="text-sm text-muted-foreground">
            Manage your trading strategies
          </p>
        </div>
        <Link href="/strategies/new">
          <Button size="sm">
            <Plus className="mr-1 h-4 w-4" />
            New Strategy
          </Button>
        </Link>
      </div>

      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search strategies..."
          className="pl-9"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
          Loading strategies...
        </div>
      ) : error ? (
        <QueryErrorState
          title="Unable to load strategies"
          error={error}
          onRetry={() => refetch()}
        />
      ) : (
        <StrategyList
          strategies={filteredStrategies}
          onDelete={handleDelete}
          onClone={handleClone}
        />
      )}
    </div>
  );
}
