"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Loader2, FlaskConical, GitBranch, BarChart3 } from "lucide-react";
import { useStrategies } from "@/hooks/useStrategy";
import { api } from "@/lib/api";
import { useQueryClient, useMutation, useQuery } from "@tanstack/react-query";
import { formatDate, formatNumber, cn } from "@/lib/utils";

export default function ExperimentsPage() {
  const { data: strategiesData } = useStrategies(1, 100);
  const strategies = strategiesData?.items ?? [];
  const queryClient = useQueryClient();

  const [selectedStrategy, setSelectedStrategy] = useState("");
  const [sweepResult, setSweepResult] = useState<any>(null);

  const sweepMutation = useMutation({
    mutationFn: (data: any) => api.createSweep(data),
    onSuccess: (result) => setSweepResult(result),
  });

  const walkForwardMutation = useMutation({
    mutationFn: (data: any) => api.createWalkForward(data),
  });

  const handleSweep = () => {
    if (!selectedStrategy) return;
    sweepMutation.mutate({
      strategy_id: selectedStrategy,
      name: "Parameter Sweep",
      param_grid: {
        fast_period: [5, 10, 15, 20],
        slow_period: [20, 30, 40, 50, 60],
      },
      backtest_config: {
        start_date: "2020-01-02",
        end_date: "2023-12-31",
        symbols: ["AAPL", "MSFT"],
        initial_capital: 1000000,
        frequency: "1d",
        commission_model: "per_share",
        commission_value: 0.005,
        slippage_model: "fixed",
        slippage_value: 5.0,
        max_position_pct: 0.1,
        max_portfolio_heat: 1.0,
        drawdown_halt_threshold: 0.25,
        max_sector_concentration: 0.3,
        allow_short: false,
        borrow_rate_bps: 50,
      },
    });
  };

  const handleWalkForward = () => {
    if (!selectedStrategy) return;
    walkForwardMutation.mutate({
      strategy_id: selectedStrategy,
      name: "Walk-Forward",
      n_splits: 5,
      backtest_config: {
        start_date: "2018-01-02",
        end_date: "2023-12-31",
        symbols: ["AAPL", "MSFT"],
        initial_capital: 1000000,
        frequency: "1d",
        commission_model: "per_share",
        commission_value: 0.005,
        slippage_model: "fixed",
        slippage_value: 5.0,
        max_position_pct: 0.1,
        max_portfolio_heat: 1.0,
        drawdown_halt_threshold: 0.25,
        max_sector_concentration: 0.3,
        allow_short: false,
        borrow_rate_bps: 50,
      },
    });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Experiments</h1>
        <p className="text-sm text-muted-foreground">
          Parameter sweeps, walk-forward optimization, and sensitivity analysis
        </p>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm">Select Strategy</CardTitle>
        </CardHeader>
        <CardContent>
          <Select value={selectedStrategy} onValueChange={setSelectedStrategy}>
            <SelectTrigger className="max-w-md">
              <SelectValue placeholder="Choose a strategy..." />
            </SelectTrigger>
            <SelectContent>
              {strategies.map((s: any) => (
                <SelectItem key={s.id} value={s.id}>
                  {s.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </CardContent>
      </Card>

      <Tabs defaultValue="sweep">
        <TabsList>
          <TabsTrigger value="sweep" className="text-xs">
            <FlaskConical className="mr-1 h-3.5 w-3.5" />
            Parameter Sweep
          </TabsTrigger>
          <TabsTrigger value="walkforward" className="text-xs">
            <GitBranch className="mr-1 h-3.5 w-3.5" />
            Walk-Forward
          </TabsTrigger>
        </TabsList>

        <TabsContent value="sweep" className="space-y-4">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm">Grid Search Parameters</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-xs text-muted-foreground">
                Define parameter ranges to sweep. Each combination will be backtested
                and ranked by Sharpe ratio.
              </p>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <Label className="text-xs">fast_period (min, max, step)</Label>
                  <div className="flex gap-1">
                    <Input type="number" className="h-8 text-xs" defaultValue={5} disabled />
                    <Input type="number" className="h-8 text-xs" defaultValue={20} disabled />
                    <Input type="number" className="h-8 text-xs" defaultValue={5} disabled />
                  </div>
                </div>
                <div>
                  <Label className="text-xs">slow_period (min, max, step)</Label>
                  <div className="flex gap-1">
                    <Input type="number" className="h-8 text-xs" defaultValue={20} disabled />
                    <Input type="number" className="h-8 text-xs" defaultValue={60} disabled />
                    <Input type="number" className="h-8 text-xs" defaultValue={10} disabled />
                  </div>
                </div>
              </div>
              <Button
                size="sm"
                onClick={handleSweep}
                disabled={!selectedStrategy || sweepMutation.isPending}
              >
                {sweepMutation.isPending ? (
                  <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" />
                ) : (
                  <FlaskConical className="mr-1 h-3.5 w-3.5" />
                )}
                Run Sweep
              </Button>
            </CardContent>
          </Card>

          {sweepResult && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Sweep Results</CardTitle>
              </CardHeader>
              <CardContent>
                <pre className="text-xs font-mono bg-muted p-3 rounded-lg overflow-auto max-h-96">
                  {JSON.stringify(sweepResult, null, 2)}
                </pre>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        <TabsContent value="walkforward" className="space-y-4">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm">Walk-Forward Optimization</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-xs text-muted-foreground">
                Splits data into rolling in-sample and out-of-sample windows to validate
                strategy robustness against overfitting.
              </p>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <Label className="text-xs">Number of Splits</Label>
                  <Input type="number" className="h-8 text-xs" defaultValue={5} disabled />
                </div>
                <div>
                  <Label className="text-xs">Train Ratio</Label>
                  <Input type="number" step="0.1" className="h-8 text-xs" defaultValue={0.7} disabled />
                </div>
              </div>
              <Button
                size="sm"
                onClick={handleWalkForward}
                disabled={!selectedStrategy || walkForwardMutation.isPending}
              >
                {walkForwardMutation.isPending ? (
                  <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" />
                ) : (
                  <GitBranch className="mr-1 h-3.5 w-3.5" />
                )}
                Run Walk-Forward
              </Button>
            </CardContent>
          </Card>

          {walkForwardMutation.data && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Walk-Forward Results</CardTitle>
              </CardHeader>
              <CardContent>
                <pre className="text-xs font-mono bg-muted p-3 rounded-lg overflow-auto max-h-96">
                  {JSON.stringify(walkForwardMutation.data, null, 2)}
                </pre>
              </CardContent>
            </Card>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
