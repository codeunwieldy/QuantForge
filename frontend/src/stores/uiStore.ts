import { create } from "zustand";

interface UIState {
  sidebarOpen: boolean;
  theme: "dark" | "light";
  explainDrawerOpen: boolean;
  explainDrawerData: {
    backtestId: string;
    date: string;
    symbol: string;
  } | null;
  toggleSidebar: () => void;
  setSidebarOpen: (open: boolean) => void;
  setTheme: (theme: "dark" | "light") => void;
  openExplainDrawer: (backtestId: string, date: string, symbol: string) => void;
  closeExplainDrawer: () => void;
}

export const useUIStore = create<UIState>((set) => ({
  sidebarOpen: true,
  theme: "dark",
  explainDrawerOpen: false,
  explainDrawerData: null,

  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  setTheme: (theme) => set({ theme }),

  openExplainDrawer: (backtestId, date, symbol) =>
    set({
      explainDrawerOpen: true,
      explainDrawerData: { backtestId, date, symbol },
    }),

  closeExplainDrawer: () =>
    set({ explainDrawerOpen: false, explainDrawerData: null }),
}));
