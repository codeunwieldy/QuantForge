"use client";

import { Button } from "@/components/ui/button";
import { useCancelBacktest, useDeleteBacktest } from "@/hooks/useBacktest";
import type { Backtest, BacktestListItem } from "@/types/backtest";

interface BacktestActionButtonsProps {
  backtest: Pick<Backtest, "id" | "status"> | Pick<BacktestListItem, "id" | "status">;
  compact?: boolean;
  onDeleted?: () => void;
}

export function BacktestActionButtons({
  backtest,
  compact = false,
  onDeleted,
}: BacktestActionButtonsProps) {
  const cancelMutation = useCancelBacktest();
  const deleteMutation = useDeleteBacktest();
  const size = compact ? "sm" : "default";

  const handleCancel = async () => {
    if (!window.confirm("Cancel this backtest? The worker will stop at the next safe checkpoint.")) {
      return;
    }
    await cancelMutation.mutateAsync(backtest.id);
  };

  const handleDelete = async () => {
    if (!window.confirm("Delete this backtest and its stored results? This cannot be undone.")) {
      return;
    }
    await deleteMutation.mutateAsync(backtest.id);
    onDeleted?.();
  };

  if (backtest.status === "pending" || backtest.status === "running") {
    return (
      <Button
        variant="outline"
        size={size}
        disabled={cancelMutation.isPending}
        onClick={(event) => {
          event.preventDefault();
          event.stopPropagation();
          void handleCancel();
        }}
      >
        Cancel Backtest
      </Button>
    );
  }

  if (backtest.status === "cancelling") {
    return (
      <Button variant="outline" size={size} disabled>
        Cancelling...
      </Button>
    );
  }

  return (
    <Button
      variant="outline"
      size={size}
      disabled={deleteMutation.isPending}
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        void handleDelete();
      }}
    >
      Delete Backtest
    </Button>
  );
}
