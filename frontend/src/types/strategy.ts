export interface Strategy {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  source_type: "python" | "yaml" | "visual";
  source_code: string;
  compiled_ir: Record<string, unknown> | null;
  version: number;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface StrategyListItem {
  id: string;
  name: string;
  description: string | null;
  source_type: string;
  version: number;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface CompileResult {
  success: boolean;
  ir: Record<string, unknown> | null;
  errors: string[];
  warnings: string[];
}

export interface StrategyCreateInput {
  name: string;
  description?: string;
  source_type: string;
  source_code: string;
}
