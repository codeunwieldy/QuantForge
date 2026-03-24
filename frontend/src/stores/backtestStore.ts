import { create } from "zustand";
import type { Backtest, BacktestListItem, BacktestResults } from "@/types/backtest";

interface BacktestState {
  backtests: BacktestListItem[];
  currentBacktest: Backtest | null;
  currentResults: BacktestResults | null;
  runningBacktestIds: Set<string>;
  loading: boolean;
  error: string | null;
  setBacktests: (backtests: BacktestListItem[]) => void;
  setCurrentBacktest: (backtest: Backtest | null) => void;
  setCurrentResults: (results: BacktestResults | null) => void;
  addRunning: (id: string) => void;
  removeRunning: (id: string) => void;
  updateProgress: (id: string, progress: number) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
}

export const useBacktestStore = create<BacktestState>((set) => ({
  backtests: [],
  currentBacktest: null,
  currentResults: null,
  runningBacktestIds: new Set(),
  loading: false,
  error: null,

  setBacktests: (backtests) => set({ backtests }),
  setCurrentBacktest: (backtest) => set({ currentBacktest: backtest }),
  setCurrentResults: (results) => set({ currentResults: results }),
  addRunning: (id) =>
    set((s) => ({
      runningBacktestIds: new Set([...s.runningBacktestIds, id]),
    })),
  removeRunning: (id) =>
    set((s) => {
      const next = new Set(s.runningBacktestIds);
      next.delete(id);
      return { runningBacktestIds: next };
    }),
  updateProgress: (id, progress) =>
    set((s) => ({
      backtests: s.backtests.map((b) =>
        b.id === id ? { ...b, progress } : b
      ),
    })),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),
}));
