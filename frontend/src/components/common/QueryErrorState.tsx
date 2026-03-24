"use client";

import { AlertCircle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { getApiErrorHint, getApiErrorMessage } from "@/lib/api";
import { cn } from "@/lib/utils";

interface QueryErrorStateProps {
  title?: string;
  error: unknown;
  onRetry?: () => void | Promise<unknown>;
  className?: string;
}

export function QueryErrorState({
  title = "Unable to load data",
  error,
  onRetry,
  className,
}: QueryErrorStateProps) {
  const message = getApiErrorMessage(error);
  const hint = getApiErrorHint(error);

  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-lg border border-red-500/20 bg-red-500/5 px-6 py-8 text-center",
        className
      )}
    >
      <AlertCircle className="h-5 w-5 text-red-400" />
      <p className="mt-3 text-sm font-semibold">{title}</p>
      <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{message}</p>
      {hint && <p className="mt-2 max-w-2xl text-xs text-muted-foreground">{hint}</p>}
      {onRetry && (
        <Button
          variant="outline"
          size="sm"
          className="mt-4"
          onClick={() => {
            void onRetry();
          }}
        >
          <RefreshCw className="mr-1 h-3.5 w-3.5" />
          Retry
        </Button>
      )}
    </div>
  );
}
