import { create } from "zustand";
import type { Strategy, StrategyListItem } from "@/types/strategy";

interface StrategyState {
  strategies: StrategyListItem[];
  currentStrategy: Strategy | null;
  loading: boolean;
  error: string | null;
  setStrategies: (strategies: StrategyListItem[]) => void;
  setCurrentStrategy: (strategy: Strategy | null) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
  removeStrategy: (id: string) => void;
}

export const useStrategyStore = create<StrategyState>((set) => ({
  strategies: [],
  currentStrategy: null,
  loading: false,
  error: null,

  setStrategies: (strategies) => set({ strategies }),
  setCurrentStrategy: (strategy) => set({ currentStrategy: strategy }),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),
  removeStrategy: (id) =>
    set((s) => ({
      strategies: s.strategies.filter((st) => st.id !== id),
    })),
}));
