"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import { api } from "@/lib/api";
import { BacktestWebSocket, type WSProgressEvent } from "@/lib/websocket";

export function useBacktestProgress(backtestId: string | null) {
  const wsRef = useRef<BacktestWebSocket | null>(null);
  const [progress, setProgress] = useState(0);
  const [status, setStatus] = useState<"idle" | "running" | "cancelling" | "completed" | "cancelled" | "error">("idle");
  const [message, setMessage] = useState("");
  const [resultsSummary, setResultsSummary] = useState<WSProgressEvent["results_summary"] | null>(null);

  useEffect(() => {
    if (!backtestId) return;

    const ws = new BacktestWebSocket(backtestId);
    wsRef.current = ws;
    let cancelled = false;

    setStatus("running");

    const unsubscribe = ws.onEvent((event) => {
      switch (event.type) {
        case "progress":
          setProgress(event.progress ?? 0);
          setMessage(event.message ?? "");
          if ((event.message ?? "").toLowerCase().includes("cancel")) {
            setStatus("cancelling");
          }
          break;
        case "completed":
          setProgress(1);
          setStatus("completed");
          setResultsSummary(event.results_summary ?? null);
          break;
        case "cancelled":
          setStatus("cancelled");
          setMessage(event.message ?? "Backtest cancelled.");
          break;
        case "error":
          setStatus("error");
          setMessage(event.message ?? "An error occurred");
          break;
      }
    });

    ws.connect();

    const poll = async () => {
      try {
        const backtest = await api.getBacktest(backtestId);
        if (cancelled) {
          return;
        }
        setProgress(backtest.progress ?? 0);
        if (backtest.status === "completed") {
          setStatus("completed");
          setProgress(1);
          return;
        }
        if (backtest.status === "cancelled") {
          setStatus("cancelled");
          setMessage(backtest.error_message ?? "Backtest cancelled.");
          return;
        }
        if (backtest.status === "failed") {
          setStatus("error");
          setMessage(backtest.error_message ?? "Backtest failed.");
          return;
        }
        if (backtest.status === "cancelling") {
          setStatus("cancelling");
          setMessage(backtest.error_message ?? "Cancellation requested.");
          return;
        }
        if (backtest.status === "running" || backtest.status === "pending") {
          setStatus("running");
        }
      } catch {
        // Keep websocket as the primary signal if polling fails.
      }
    };

    poll();
    const intervalId = window.setInterval(poll, 3000);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
      unsubscribe();
      ws.close();
    };
  }, [backtestId]);

  const disconnect = useCallback(() => {
    wsRef.current?.close();
  }, []);

  return { progress, status, message, resultsSummary, disconnect };
}
