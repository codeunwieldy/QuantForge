import { API_BASE } from "@/lib/api";

const WS_BASE = API_BASE.replace(/^http/, "ws");

export interface WSProgressEvent {
  type: "progress" | "completed" | "cancelled" | "error";
  progress?: number;
  message?: string;
  results_summary?: {
    sharpe: number;
    total_return: number;
    max_drawdown: number;
    n_trades: number;
  };
}

export type WSEventHandler = (event: WSProgressEvent) => void;

export class BacktestWebSocket {
  private ws: WebSocket | null = null;
  private backtestId: string;
  private handlers: WSEventHandler[] = [];
  private reconnectAttempts = 0;
  private maxReconnects = 5;
  private closedManually = false;

  constructor(backtestId: string) {
    this.backtestId = backtestId;
  }

  private emit(event: WSProgressEvent): void {
    this.handlers.forEach((handler) => handler(event));
  }

  connect(): void {
    this.closedManually = false;
    const url = `${WS_BASE}/ws/backtests/${this.backtestId}`;
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      this.reconnectAttempts = 0;
    };

    this.ws.onmessage = (event) => {
      try {
        const data: WSProgressEvent = JSON.parse(event.data);
        this.emit(data);

        if (data.type === "completed" || data.type === "cancelled" || data.type === "error") {
          this.close();
        }
      } catch {
        // Ignore parse errors
      }
    };

    this.ws.onclose = () => {
      if (this.closedManually) {
        return;
      }

      if (this.reconnectAttempts < this.maxReconnects) {
        this.reconnectAttempts++;
        setTimeout(() => this.connect(), 1000 * this.reconnectAttempts);
        return;
      }

      this.emit({
        type: "error",
        message: `Unable to connect to live backtest updates at ${WS_BASE}.`,
      });
    };

    this.ws.onerror = () => {
      // Error handling done in onclose
    };
  }

  onEvent(handler: WSEventHandler): () => void {
    this.handlers.push(handler);
    return () => {
      this.handlers = this.handlers.filter((h) => h !== handler);
    };
  }

  close(): void {
    this.closedManually = true;
    this.maxReconnects = 0;
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}
