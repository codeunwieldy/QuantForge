"use client";

import { StrategyCard } from "./StrategyCard";
import type { StrategyListItem } from "@/types/strategy";

interface StrategyListProps {
  strategies: StrategyListItem[];
  onDelete?: (id: string) => void;
  onClone?: (id: string) => void;
}

export function StrategyList({ strategies, onDelete, onClone }: StrategyListProps) {
  if (strategies.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-center">
        <p className="text-lg text-muted-foreground">No strategies yet</p>
        <p className="text-sm text-muted-foreground mt-1">
          Create your first strategy to get started
        </p>
      </div>
    );
  }

  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      {strategies.map((strategy) => (
        <StrategyCard
          key={strategy.id}
          strategy={strategy}
          onDelete={onDelete}
          onClone={onClone}
        />
      ))}
    </div>
  );
}
