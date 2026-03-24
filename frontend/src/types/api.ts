export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface User {
  id: string;
  email: string;
  display_name: string | null;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: User;
}

export interface ErrorResponse {
  error: string;
  detail?: unknown;
  code?: string;
}

export interface ProviderStatusResponse {
  polygon: {
    configured: boolean;
    base_url: string;
  };
}

export interface ProviderSyncRequest {
  provider: "local" | "polygon";
  symbols: string[];
  universe_name?: string;
  frequency: string;
  start_date?: string;
  end_date?: string;
  start_datetime?: string;
  end_datetime?: string;
}

export interface ProviderSyncResult {
  provider: string;
  frequency: string;
  symbols: Array<{
    symbol: string;
    rows: number;
    frequency: string;
  }>;
}

export interface UniverseListItem {
  name: string;
  latest_effective_date: string;
  versions: number;
  latest_symbol_count: number;
  source: string;
}

export interface UniverseListResponse {
  items: UniverseListItem[];
}

export interface UniverseUploadResult {
  name: string;
  effective_date: string;
  symbol_count: number;
}

export interface OhlcvRow {
  symbol: string;
  date?: string;
  timestamp?: string;
  session_date?: string;
  frequency?: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface OhlcvResponse {
  data: OhlcvRow[];
  count: number;
  symbols: string[];
}

export interface SymbolListResponse {
  symbols: string[];
  count: number;
}
