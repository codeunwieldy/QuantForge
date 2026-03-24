"use client";

import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { ArrowLeft } from "lucide-react";
import { StrategyEditor } from "@/components/strategy/StrategyEditor";
import { useStrategy, useUpdateStrategy, useCompileStrategy, usePreflightCompileStrategy } from "@/hooks/useStrategy";
import type { CompileResult } from "@/types/strategy";

export default function EditStrategyPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;
  const { data: strategy, isLoading } = useStrategy(id);
  const updateMutation = useUpdateStrategy();
  const compileMutation = useCompileStrategy();
  const preflightMutation = usePreflightCompileStrategy();

  const handleSave = async (data: {
    name: string;
    description: string;
    source_type: string;
    source_code: string;
  }) => {
    try {
      await updateMutation.mutateAsync({ id, data });
      router.push(`/strategies/${id}`);
    } catch (err) {
      console.error("Failed to update strategy:", err);
    }
  };

  const handleCompile = async (strategyId: string): Promise<CompileResult> => {
    const result = await compileMutation.mutateAsync(strategyId);
    return result;
  };

  const handlePreflightCompile = async (data: {
    source_type: string;
    source_code: string;
  }): Promise<CompileResult> => {
    return preflightMutation.mutateAsync(data);
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
        Loading strategy...
      </div>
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
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <Link href={`/strategies/${id}`}>
          <Button variant="ghost" size="icon" className="h-8 w-8">
            <ArrowLeft className="h-4 w-4" />
          </Button>
        </Link>
        <div>
          <h1 className="text-2xl font-bold">Edit Strategy</h1>
          <p className="text-sm text-muted-foreground">{strategy.name}</p>
        </div>
      </div>

      <StrategyEditor
        initialName={strategy.name}
        initialDescription={strategy.description || ""}
        initialSourceType={strategy.source_type}
        initialSourceCode={strategy.source_code}
        onSave={handleSave}
        onCompile={handleCompile}
        onPreflightCompile={handlePreflightCompile}
        strategyId={id}
        saving={updateMutation.isPending}
      />
    </div>
  );
}
