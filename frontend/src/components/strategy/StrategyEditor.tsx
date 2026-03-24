"use client";

import type { ChangeEvent } from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { AlertCircle, CheckCircle2, Loader2, Play, Upload } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { getApiErrorMessage } from "@/lib/api";
import type { CompileResult } from "@/types/strategy";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), { ssr: false });

const DEFAULT_STRATEGY = `from engine.strategy.ir import BaseStrategy, SignalFrame, StrategyData

class MyStrategy(BaseStrategy):
    """Custom trading strategy."""

    fast_period: int = 10
    slow_period: int = 30
    warmup_period: int = 30
    entry_threshold: float = 0.001
    exit_threshold: float = -0.001

    def generate_signals(self, data: StrategyData) -> SignalFrame:
        ohlcv = data.ohlcv
        if len(ohlcv) < self.slow_period:
            return SignalFrame(signal={data.symbol: 0.0})

        closes = ohlcv["close"]
        fast_ma = closes.rolling_mean(self.fast_period)
        slow_ma = closes.rolling_mean(self.slow_period)

        idx = min(data.current_bar_idx, len(closes) - 1)
        fast_val = float(fast_ma[idx]) if fast_ma[idx] is not None else 0.0
        slow_val = float(slow_ma[idx]) if slow_ma[idx] is not None else 0.0

        signal = (fast_val - slow_val) / slow_val if slow_val > 0 else 0.0
        return SignalFrame(signal={data.symbol: signal})
`;

const OPENING_LONG_TEMPLATE = `from engine.strategy.opening_long import OpeningLong5mNasdaq100

class OpeningLong5mNasdaq100Strategy(OpeningLong5mNasdaq100):
    """Mechanical Nasdaq-100 5 minute opening long setup."""

    ranking_top_n: int = 10
    max_setups_per_day: int = 4
    universe_name: str = "nasdaq100"
    timezone: str = "America/New_York"
    overnight_session_start: str = "04:00"
    overnight_session_end: str = "09:29"
    ranking_time: str = "09:30"
    evaluation_time: str = "09:35"
    entry_time: str = "09:40"
    session_close_time: str = "10:30"
    reference_session_end_time: str = "15:55"
    ema_period: int = 200
    displacement_body_ratio: float = 0.85
    displacement_body_multiplier: float = 1.5
    candle3_body_fraction: float = 0.5
    retracement_floor_fraction: float = 0.7
    yesterday_range_floor: float = 0.5
    split_target_floor: float = 0.8
    fixed_risk_dollars: float = 100.0
    reward_to_risk: float = 1.0
    allow_partial_exit: bool = True
    require_retracement_confirmation: bool = False
`;

const BLOCKED_IMPORT_ROOTS = new Set([
  "os",
  "sys",
  "subprocess",
  "shutil",
  "pathlib",
  "socket",
  "http",
  "urllib",
  "requests",
  "ftplib",
  "ctypes",
  "pickle",
]);

const STRATEGY_TEMPLATES = {
  custom: {
    label: "Momentum Starter",
    sourceType: "python",
    sourceCode: DEFAULT_STRATEGY,
    suggestedName: "My Strategy",
  },
  openingLong5m: {
    label: "Opening 5m Long",
    sourceType: "python",
    sourceCode: OPENING_LONG_TEMPLATE,
    suggestedName: "Opening Long 5m Nasdaq100",
  },
} as const;

interface StrategyEditorProps {
  initialName?: string;
  initialDescription?: string;
  initialSourceType?: string;
  initialSourceCode?: string;
  onSave: (data: { name: string; description: string; source_type: string; source_code: string }) => void;
  onCompile?: (id: string) => Promise<CompileResult>;
  onPreflightCompile?: (data: { source_type: string; source_code: string }) => Promise<CompileResult>;
  strategyId?: string;
  saving?: boolean;
}

interface ImportReview {
  detectedEntry: string | null;
  lineCount: number;
  imports: string[];
  blockedImports: string[];
  parameters: Array<{ name: string; value: string }>;
  notes: string[];
}

export function StrategyEditor({
  initialName = "",
  initialDescription = "",
  initialSourceType = "python",
  initialSourceCode = DEFAULT_STRATEGY,
  onSave,
  onCompile,
  onPreflightCompile,
  strategyId,
  saving = false,
}: StrategyEditorProps) {
  const [name, setName] = useState(initialName);
  const [description, setDescription] = useState(initialDescription);
  const [sourceType, setSourceType] = useState(initialSourceType);
  const [sourceCode, setSourceCode] = useState(initialSourceCode);
  const [sourceFileName, setSourceFileName] = useState<string | null>(null);
  const [selectedTemplate, setSelectedTemplate] = useState<keyof typeof STRATEGY_TEMPLATES>("custom");
  const [compileResult, setCompileResult] = useState<CompileResult | null>(null);
  const [compileMode, setCompileMode] = useState<"draft" | "saved" | null>(null);
  const [compiling, setCompiling] = useState(false);
  const [preflighting, setPreflighting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const importReview = useMemo(
    () => analyzeStrategySource(sourceCode, sourceType),
    [sourceCode, sourceType]
  );

  useEffect(() => {
    if (initialSourceCode.includes("OpeningLong5mNasdaq100")) {
      setSelectedTemplate("openingLong5m");
      return;
    }
    setSelectedTemplate("custom");
  }, [initialSourceCode]);

  const runPreflightCompile = async (nextCode = sourceCode, nextType = sourceType) => {
    if (!onPreflightCompile) {
      return;
    }

    setPreflighting(true);
    setCompileMode("draft");
    try {
      const result = await onPreflightCompile({ source_type: nextType, source_code: nextCode });
      setCompileResult(result);
    } catch (err) {
      setCompileResult({
        success: false,
        ir: null,
        errors: [getApiErrorMessage(err, "Draft validation failed.")],
        warnings: [],
      });
    } finally {
      setPreflighting(false);
    }
  };

  const handleCompile = async () => {
    if (!onCompile || !strategyId) {
      return;
    }

    setCompiling(true);
    setCompileMode("saved");
    try {
      const result = await onCompile(strategyId);
      setCompileResult(result);
    } catch (err) {
      setCompileResult({
        success: false,
        ir: null,
        errors: [getApiErrorMessage(err, "Strategy compilation failed.")],
        warnings: [],
      });
    } finally {
      setCompiling(false);
    }
  };

  const handleSave = () => {
    onSave({ name, description, source_type: sourceType, source_code: sourceCode });
  };

  const handleTemplateChange = (templateKey: keyof typeof STRATEGY_TEMPLATES) => {
    const template = STRATEGY_TEMPLATES[templateKey];
    setSelectedTemplate(templateKey);
    setSourceType(template.sourceType);
    setSourceCode(template.sourceCode);
    setSourceFileName(null);
    if (!strategyId) {
      setName(template.suggestedName);
    }
  };

  const handleParameterChange = (parameterName: string, nextValue: string) => {
    const escaped = parameterName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const pattern = new RegExp(`^(\\s*${escaped}\\s*(?::[^=]+)?=\\s*).+$`, "m");
    setSourceCode((current) => current.replace(pattern, `$1${nextValue}`));
  };

  const handleImportFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }

    const text = await file.text();
    const nextType = inferSourceType(file.name);
    const suggestedName = file.name.replace(/\.(py|ya?ml|txt)$/i, "");

    setSourceCode(text);
    setSourceType(nextType);
    setSourceFileName(file.name);
    setSelectedTemplate("custom");
    if (!name.trim() && suggestedName) {
      setName(suggestedName);
    }

    if (onPreflightCompile) {
      await runPreflightCompile(text, nextType);
    }

    event.target.value = "";
  };

  const validationLabel =
    compileMode === "draft"
      ? compileResult?.success
        ? "Draft Validation Passed"
        : "Draft Validation Failed"
      : compileResult?.success
        ? "Compilation Successful"
        : "Compilation Failed";

  return (
    <div className="flex h-[calc(100vh-8rem)] gap-4">
      <div className="flex flex-1 flex-col overflow-hidden rounded-lg border">
        <div className="flex items-center justify-between border-b bg-card px-4 py-2">
          <div className="flex items-center gap-2">
            <Select value={sourceType} onValueChange={(value) => {
              setSelectedTemplate("custom");
              setSourceType(value);
            }}>
              <SelectTrigger className="h-7 w-28 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="python">Python</SelectItem>
                <SelectItem value="yaml">YAML</SelectItem>
              </SelectContent>
            </Select>
            {sourceFileName && (
              <Badge variant="outline" className="text-[11px]">
                {sourceFileName}
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".py,.yaml,.yml,.txt"
              className="hidden"
              onChange={handleImportFile}
            />
            <Button size="sm" variant="outline" onClick={() => fileInputRef.current?.click()}>
              <Upload className="mr-1 h-3 w-3" />
              Import
            </Button>
            {onPreflightCompile && (
              <Button size="sm" variant="outline" onClick={() => runPreflightCompile()} disabled={preflighting}>
                {preflighting ? <Loader2 className="mr-1 h-3 w-3 animate-spin" /> : <Play className="mr-1 h-3 w-3" />}
                Validate Draft
              </Button>
            )}
            {onCompile && strategyId && (
              <Button size="sm" variant="outline" onClick={handleCompile} disabled={compiling}>
                {compiling ? <Loader2 className="mr-1 h-3 w-3 animate-spin" /> : <Play className="mr-1 h-3 w-3" />}
                Compile Saved
              </Button>
            )}
          </div>
        </div>
        <div className="flex-1">
          <MonacoEditor
            height="100%"
            language={sourceType === "yaml" ? "yaml" : "python"}
            theme="vs-dark"
            value={sourceCode}
            onChange={(value) => {
              setSelectedTemplate("custom");
              setSourceCode(value || "");
            }}
            options={{
              minimap: { enabled: false },
              fontSize: 13,
              lineNumbers: "on",
              scrollBeyondLastLine: false,
              wordWrap: "on",
              tabSize: 4,
              automaticLayout: true,
            }}
          />
        </div>
      </div>

      <div className="flex w-96 flex-col gap-4 overflow-y-auto">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Strategy Details</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <Label className="text-xs">Template</Label>
              <Select value={selectedTemplate} onValueChange={(value: keyof typeof STRATEGY_TEMPLATES) => handleTemplateChange(value)}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(STRATEGY_TEMPLATES).map(([key, template]) => (
                    <SelectItem key={key} value={key}>
                      {template.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label htmlFor="name" className="text-xs">Name</Label>
              <Input id="name" value={name} onChange={(e) => setName(e.target.value)} placeholder="My Strategy" />
            </div>
            <div>
              <Label htmlFor="desc" className="text-xs">Description</Label>
              <textarea
                id="desc"
                className="min-h-[80px] flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe your strategy..."
              />
            </div>
            <div className="rounded-md border border-border/70 bg-muted/20 px-3 py-2 text-xs text-muted-foreground">
              Import a local `.py` or `.yaml` strategy file, validate the draft before saving, then compile the stored version when you are ready to run it.
            </div>
            <Button className="w-full" onClick={handleSave} disabled={saving || !name}>
              {saving ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              {strategyId ? "Update Strategy" : "Create Strategy"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Import Review</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <MetricRow label="Entry point" value={importReview.detectedEntry ?? "Not detected"} />
              <MetricRow label="Lines" value={String(importReview.lineCount)} />
              <MetricRow label="Imports" value={String(importReview.imports.length)} />
              <MetricRow label="Parameters" value={String(importReview.parameters.length)} />
            </div>

            {sourceFileName && (
              <div className="rounded-md border border-border/60 bg-muted/10 px-3 py-2 text-xs">
                <span className="text-muted-foreground">Imported file:</span>{" "}
                <span className="font-medium">{sourceFileName}</span>
              </div>
            )}

            <div className="space-y-2">
              <p className="text-xs font-medium text-muted-foreground">Detected imports</p>
              <div className="flex flex-wrap gap-1">
                {importReview.imports.length > 0 ? (
                  importReview.imports.map((item) => (
                    <Badge key={item} variant="outline" className="text-[11px]">
                      {item}
                    </Badge>
                  ))
                ) : (
                  <p className="text-xs text-muted-foreground">No imports detected.</p>
                )}
              </div>
            </div>

            <div className="space-y-2">
              <p className="text-xs font-medium text-muted-foreground">Detected parameters</p>
              <div className="flex flex-wrap gap-1">
                {importReview.parameters.length > 0 ? (
                  importReview.parameters.map((parameter) => (
                    <Badge key={parameter.name} variant="secondary" className="text-[11px]">
                      {parameter.name}={parameter.value}
                    </Badge>
                  ))
                ) : (
                  <p className="text-xs text-muted-foreground">No class-level parameters detected.</p>
                )}
              </div>
            </div>

            {importReview.blockedImports.length > 0 && (
              <div className="rounded-md border border-yellow-500/20 bg-yellow-500/10 px-3 py-2 text-xs text-yellow-300">
                Blocked imports detected: {importReview.blockedImports.join(", ")}
              </div>
            )}

            {importReview.notes.length > 0 && (
              <div className="space-y-1 rounded-md border border-border/60 bg-muted/10 px-3 py-2">
                {importReview.notes.map((note) => (
                  <p key={note} className="text-xs text-muted-foreground">
                    {note}
                  </p>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {sourceType === "python" && importReview.parameters.length > 0 && (
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm">Structured Parameters</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {importReview.parameters.map((parameter) => (
                <div key={parameter.name}>
                  <Label className="text-xs">{parameter.name}</Label>
                  <Input
                    value={parameter.value}
                    onChange={(event) => handleParameterChange(parameter.name, event.target.value)}
                    className="font-mono text-xs"
                  />
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {compileResult && (
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-sm">
                {compileResult.success ? (
                  <>
                    <CheckCircle2 className="h-4 w-4 text-green-400" />
                    {validationLabel}
                  </>
                ) : (
                  <>
                    <AlertCircle className="h-4 w-4 text-red-400" />
                    {validationLabel}
                  </>
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {compileResult.errors.length > 0 && (
                <div className="space-y-1">
                  {compileResult.errors.map((err, index) => (
                    <p key={index} className="text-xs font-mono text-red-400">
                      {err}
                    </p>
                  ))}
                </div>
              )}
              {compileResult.warnings.length > 0 && (
                <div className="space-y-1">
                  {compileResult.warnings.map((warning, index) => (
                    <p key={index} className="text-xs font-mono text-yellow-400">
                      {warning}
                    </p>
                  ))}
                </div>
              )}
              {compileResult.success && compileResult.ir && (
                <pre className="max-h-48 overflow-auto rounded bg-muted p-2 text-xs font-mono">
                  {JSON.stringify(compileResult.ir, null, 2)}
                </pre>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}

function inferSourceType(filename: string): string {
  if (/\.(ya?ml)$/i.test(filename)) {
    return "yaml";
  }
  return "python";
}

function analyzeStrategySource(sourceCode: string, sourceType: string): ImportReview {
  if (sourceType === "yaml") {
    return analyzeYamlStrategy(sourceCode);
  }

  return analyzePythonStrategy(sourceCode);
}

function analyzePythonStrategy(sourceCode: string): ImportReview {
  const lines = sourceCode.split(/\r?\n/);
  const imports = Array.from(
    new Set(
      lines
        .map((line) => line.trim())
        .flatMap((line) => {
          const importMatch = line.match(/^import\s+(.+)$/);
          if (importMatch) {
            return importMatch[1].split(",").map((item) => item.trim().split(/\s+as\s+/)[0]);
          }

          const fromMatch = line.match(/^from\s+([A-Za-z0-9_\.]+)\s+import\s+/);
          return fromMatch ? [fromMatch[1]] : [];
        })
    )
  ).filter(Boolean);
  const blockedImports = imports.filter((item) => BLOCKED_IMPORT_ROOTS.has(item.split(".")[0] ?? item));
  const classMatch = sourceCode.match(/class\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*Strategy[^)]*)\)\s*:/);
  const classIndent = classMatch ? getLineIndent(sourceCode, classMatch.index ?? 0) + 4 : 0;
  const parameters = extractPythonParameters(lines, classIndent);
  const notes: string[] = [];

  if (!classMatch) {
    notes.push("No strategy class inheriting from a Strategy base was detected yet.");
  }
  if (parameters.length === 0) {
    notes.push("No class-level parameters were detected. Add typed defaults to expose tunable inputs clearly.");
  }

  return {
    detectedEntry: classMatch?.[1] ?? null,
    lineCount: lines.length,
    imports,
    blockedImports,
    parameters,
    notes,
  };
}

function analyzeYamlStrategy(sourceCode: string): ImportReview {
  const lines = sourceCode.split(/\r?\n/);
  const typeMatch = sourceCode.match(/^\s*type:\s*([^\n#]+)/m);
  const parameters = Array.from(sourceCode.matchAll(/^\s{2,}([A-Za-z_][A-Za-z0-9_]*)\s*:\s*([^\n#]+)/gm)).map(
    (match) => ({
      name: match[1],
      value: match[2].trim(),
    })
  );

  return {
    detectedEntry: typeMatch?.[1]?.trim() ?? "yaml strategy",
    lineCount: lines.length,
    imports: [],
    blockedImports: [],
    parameters,
    notes: parameters.length === 0 ? ["No YAML parameters were detected under the strategy configuration."] : [],
  };
}

function extractPythonParameters(lines: string[], classIndent: number) {
  const parameters: Array<{ name: string; value: string }> = [];
  let inClassBlock = false;

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      continue;
    }

    if (/^class\s+/.test(trimmed)) {
      inClassBlock = true;
      continue;
    }

    const indent = line.length - line.trimStart().length;
    if (inClassBlock && indent < classIndent && !/^@/.test(trimmed)) {
      inClassBlock = false;
    }

    if (!inClassBlock || indent !== classIndent || /^def\s+/.test(trimmed) || /^class\s+/.test(trimmed)) {
      continue;
    }

    const match = trimmed.match(/^([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^=]+)?=\s*(.+)$/);
    if (match) {
      parameters.push({
        name: match[1],
        value: match[2].trim(),
      });
    }
  }

  return parameters;
}

function getLineIndent(sourceCode: string, matchIndex: number): number {
  const lineStart = sourceCode.lastIndexOf("\n", matchIndex);
  const line = sourceCode.slice(lineStart + 1, sourceCode.indexOf("\n", matchIndex + 1) === -1 ? undefined : sourceCode.indexOf("\n", matchIndex + 1));
  return line.length - line.trimStart().length;
}

function MetricRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border/60 bg-muted/10 px-3 py-2">
      <p className="text-[11px] uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="mt-1 text-sm font-medium">{value}</p>
    </div>
  );
}
