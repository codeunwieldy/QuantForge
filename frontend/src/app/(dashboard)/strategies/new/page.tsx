"use client";

import { useRouter } from "next/navigation";
import { StrategyEditor } from "@/components/strategy/StrategyEditor";
import { useCreateStrategy, usePreflightCompileStrategy } from "@/hooks/useStrategy";
import type { CompileResult } from "@/types/strategy";

export default function NewStrategyPage() {
  const router = useRouter();
  const createMutation = useCreateStrategy();
  const preflightMutation = usePreflightCompileStrategy();

  const handleSave = async (data: {
    name: string;
    description: string;
    source_type: string;
    source_code: string;
  }) => {
    try {
      const result = await createMutation.mutateAsync(data);
      router.push(`/strategies/${result.id}`);
    } catch (err) {
      console.error("Failed to create strategy:", err);
    }
  };

  const handlePreflightCompile = async (data: {
    source_type: string;
    source_code: string;
  }): Promise<CompileResult> => {
    return preflightMutation.mutateAsync(data);
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">New Strategy</h1>
        <p className="text-sm text-muted-foreground">
          Import, validate, and save a new trading strategy
        </p>
      </div>
      <StrategyEditor
        onSave={handleSave}
        onPreflightCompile={handlePreflightCompile}
        saving={createMutation.isPending}
      />
    </div>
  );
}
