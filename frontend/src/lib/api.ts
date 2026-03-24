import type {
  OhlcvResponse,
  ProviderStatusResponse,
  ProviderSyncRequest,
  ProviderSyncResult,
  SymbolListResponse,
  UniverseListResponse,
  UniverseUploadResult,
} from "@/types/api";
import type { IntradayResearch } from "@/types/backtest";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const AUTH_EXPIRED_EVENT = "quantforge:auth-expired";
const configuredTimeoutMs = Number(process.env.NEXT_PUBLIC_API_TIMEOUT_MS);
const API_TIMEOUT_MS =
  Number.isFinite(configuredTimeoutMs) && configuredTimeoutMs > 0
    ? configuredTimeoutMs
    : 8000;
const EXPLANATION_TIMEOUT_MS = 45000;

interface ApiOptions {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
  timeoutMs?: number;
}

class ApiClient {
  private baseUrl: string;
  private token: string | null = null;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  setToken(token: string | null) {
    this.token = token;
    if (token) {
      if (typeof window !== "undefined") {
        localStorage.setItem("quantforge_token", token);
      }
    } else {
      if (typeof window !== "undefined") {
        localStorage.removeItem("quantforge_token");
      }
    }
  }

  getToken(): string | null {
    if (this.token) return this.token;
    if (typeof window !== "undefined") {
      return localStorage.getItem("quantforge_token");
    }
    return null;
  }

  private handleUnauthorized() {
    const hadToken = !!this.getToken();
    this.setToken(null);

    if (hadToken && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT));
    }
  }

  private async request<T>(endpoint: string, options: ApiOptions = {}): Promise<T> {
    const { method = "GET", body, headers = {}, timeoutMs = API_TIMEOUT_MS } = options;

    const token = this.getToken();
    const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
    const requestHeaders: Record<string, string> = isFormData
      ? { ...headers }
      : {
          "Content-Type": "application/json",
          ...headers,
        };

    if (token) {
      requestHeaders["Authorization"] = `Bearer ${token}`;
    }

    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);

    try {
      const response = await fetch(`${this.baseUrl}${endpoint}`, {
        method,
        headers: requestHeaders,
        body: body ? (isFormData ? body : JSON.stringify(body)) : undefined,
        signal: controller.signal,
      });

      if (!response.ok) {
        const error = await response.json().catch(() => ({ error: "Request failed" }));
        if (response.status === 401) {
          this.handleUnauthorized();
        }
        throw new ApiError(response.status, error.error || error.detail || "Request failed", error);
      }

      if (response.status === 204) {
        return undefined as T;
      }

      return response.json();
    } catch (error) {
      if (error instanceof ApiError) {
        throw error;
      }

      if (error instanceof DOMException && error.name === "AbortError") {
        throw new ApiError(
          0,
          `Timed out waiting for a response from the backend at ${this.baseUrl} after ${timeoutMs / 1000}s.`,
          { code: "BACKEND_TIMEOUT", timeout_ms: timeoutMs }
        );
      }

      if (error instanceof TypeError) {
        throw new ApiError(
          0,
          `Could not reach the backend at ${this.baseUrl}.`,
          { code: "BACKEND_UNREACHABLE" }
        );
      }

      throw new ApiError(0, "Request failed before the backend responded.", { cause: error });
    } finally {
      window.clearTimeout(timeoutId);
    }
  }

  // Auth
  async register(email: string, password: string, displayName?: string) {
    const data = await this.request<any>("/api/v1/auth/register", {
      method: "POST",
      body: { email, password, display_name: displayName },
    });
    this.setToken(data.access_token);
    return data;
  }

  async login(email: string, password: string) {
    const data = await this.request<any>("/api/v1/auth/login", {
      method: "POST",
      body: { email, password },
    });
    this.setToken(data.access_token);
    return data;
  }

  async getMe() {
    return this.request<any>("/api/v1/auth/me");
  }

  async logout() {
    try {
      await this.request("/api/v1/auth/logout", { method: "POST" });
    } finally {
      this.setToken(null);
    }
  }

  // Strategies
  async listStrategies(page = 1, pageSize = 20) {
    return this.request<any>(`/api/v1/strategies/?page=${page}&page_size=${pageSize}`);
  }

  async getStrategy(id: string) {
    return this.request<any>(`/api/v1/strategies/${id}`);
  }

  async createStrategy(data: { name: string; description?: string; source_type: string; source_code: string }) {
    return this.request<any>("/api/v1/strategies/", { method: "POST", body: data });
  }

  async updateStrategy(id: string, data: Partial<{ name: string; description: string; source_code: string }>) {
    return this.request<any>(`/api/v1/strategies/${id}`, { method: "PUT", body: data });
  }

  async deleteStrategy(id: string) {
    return this.request<void>(`/api/v1/strategies/${id}`, { method: "DELETE" });
  }

  async compileStrategy(id: string) {
    return this.request<any>(`/api/v1/strategies/${id}/compile`, { method: "POST" });
  }

  async preflightCompileStrategy(data: { source_type: string; source_code: string }) {
    return this.request<any>("/api/v1/strategies/preflight", { method: "POST", body: data });
  }

  async cloneStrategy(id: string, name: string) {
    return this.request<any>(`/api/v1/strategies/${id}/clone`, { method: "POST", body: { name } });
  }

  // Backtests
  async runBacktest(data: { strategy_id: string; engine: string; config: any }) {
    return this.request<any>("/api/v1/backtests/run", { method: "POST", body: data });
  }

  async listBacktests(page = 1, pageSize = 20, strategyId?: string, status?: string) {
    let url = `/api/v1/backtests/?page=${page}&page_size=${pageSize}`;
    if (strategyId) url += `&strategy_id=${strategyId}`;
    if (status) url += `&status=${status}`;
    return this.request<any>(url);
  }

  async getBacktest(id: string) {
    return this.request<any>(`/api/v1/backtests/${id}`);
  }

  async getBacktestResults(id: string) {
    return this.request<any>(`/api/v1/backtests/${id}/results`);
  }

  async getBacktestTraces(id: string, page = 1, pageSize = 100, filters?: Record<string, string>) {
    let url = `/api/v1/backtests/${id}/traces?page=${page}&page_size=${pageSize}`;
    if (filters) {
      Object.entries(filters).forEach(([k, v]) => {
        if (v) url += `&${k}=${v}`;
      });
    }
    return this.request<any>(url);
  }

  async getBacktestTrades(id: string, page = 1, pageSize = 100) {
    return this.request<any>(`/api/v1/backtests/${id}/trades?page=${page}&page_size=${pageSize}`);
  }

  async getBacktestTrade(backtestId: string, tradeId: string) {
    return this.request<any>(`/api/v1/backtests/${backtestId}/trades/${tradeId}`);
  }

  async getBacktestTradeDetail(backtestId: string, tradeId: string) {
    return this.request<any>(`/api/v1/backtests/${backtestId}/trades/${tradeId}/detail`);
  }

  async cancelBacktest(id: string) {
    return this.request<any>(`/api/v1/backtests/${id}/cancel`, { method: "POST" });
  }

  async deleteBacktest(id: string) {
    return this.request<void>(`/api/v1/backtests/${id}`, { method: "DELETE" });
  }

  // Explanations
  async explainTrace(
    backtestId: string,
    date: string,
    symbol: string,
    options?: { timestamp?: string; trace_type?: string; action?: string }
  ) {
    return this.request<any>("/api/v1/explanations/", {
      method: "POST",
      body: { backtest_id: backtestId, date, symbol, ...options },
      timeoutMs: EXPLANATION_TIMEOUT_MS,
    });
  }

  async getIntradayResearch(backtestId: string) {
    return this.request<IntradayResearch>(`/api/v1/analytics/${backtestId}/intraday`);
  }

  // Analytics
  async getTearsheet(backtestId: string) {
    return this.request<any>(`/api/v1/analytics/${backtestId}/tearsheet`);
  }

  async getFactorAnalytics(backtestId: string) {
    return this.request<any>(`/api/v1/analytics/${backtestId}/factor`);
  }

  async getExecutionAnalytics(backtestId: string) {
    return this.request<any>(`/api/v1/analytics/${backtestId}/execution`);
  }

  async getRobustness(backtestId: string, nTrials = 1) {
    return this.request<any>(`/api/v1/analytics/${backtestId}/robustness?n_trials=${nTrials}`);
  }

  // Experiments
  async createSweep(data: any) {
    return this.request<any>("/api/v1/experiments/sweep", { method: "POST", body: data });
  }

  async createWalkForward(data: any) {
    return this.request<any>("/api/v1/experiments/walk-forward", { method: "POST", body: data });
  }

  async getExperiment(id: string) {
    return this.request<any>(`/api/v1/experiments/${id}`);
  }

  // Data
  async listSymbols() {
    return this.request<SymbolListResponse>("/api/v1/data/symbols");
  }

  async getOhlcv(options: {
    symbols: string;
    frequency?: string;
    start_date?: string;
    end_date?: string;
    start_datetime?: string;
    end_datetime?: string;
  }) {
    const params = new URLSearchParams({ symbols: options.symbols });
    if (options.frequency) params.set("frequency", options.frequency);
    if (options.start_date) params.set("start_date", options.start_date);
    if (options.end_date) params.set("end_date", options.end_date);
    if (options.start_datetime) params.set("start_datetime", options.start_datetime);
    if (options.end_datetime) params.set("end_datetime", options.end_datetime);
    return this.request<OhlcvResponse>(`/api/v1/data/ohlcv?${params.toString()}`);
  }

  async listSnapshots() {
    return this.request<any>("/api/v1/data/snapshots");
  }

  async getProviderStatus() {
    return this.request<ProviderStatusResponse>("/api/v1/data/providers/status");
  }

  async syncProviderData(data: ProviderSyncRequest) {
    return this.request<ProviderSyncResult>("/api/v1/data/providers/sync", { method: "POST", body: data });
  }

  async listUniverses() {
    return this.request<UniverseListResponse>("/api/v1/data/universes");
  }

  async uploadUniverseCsv(data: { universe_name: string; effective_date?: string; file: File }) {
    const formData = new FormData();
    formData.append("universe_name", data.universe_name);
    if (data.effective_date) {
      formData.append("effective_date", data.effective_date);
    }
    formData.append("file", data.file);
    return this.request<UniverseUploadResult>("/api/v1/data/universes/upload", {
      method: "POST",
      body: formData,
    });
  }
}

export class ApiError extends Error {
  status: number;
  detail: any;

  constructor(status: number, message: string, detail?: any) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export function getApiErrorMessage(error: unknown, fallback = "Request failed."): string {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return error.message || "Authentication is required.";
    }

    return error.message || fallback;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return fallback;
}

export function getApiErrorHint(error: unknown): string | null {
  if (!(error instanceof ApiError)) {
    return null;
  }

  if (error.status === 0) {
    if (error.detail?.code === "BACKEND_TIMEOUT") {
      return `The backend responded too slowly for this request. AI explanations can take longer than normal API calls, so retrying should use the longer timeout now.`;
    }
    return `The frontend is running, but it could not reach the backend at ${API_BASE}. Check WSL/Docker, the backend process, and Windows port forwarding for port 8000.`;
  }

  if (error.status === 401) {
    return "The backend requires a bearer token. Sign in at /login, or use the local dev credentials from the README if you are running the seeded environment.";
  }

  return null;
}

export const api = new ApiClient(API_BASE);
