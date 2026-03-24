"use client";

import { DataWorkspace } from "@/components/data/DataWorkspace";

export default function DataPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Data</h1>
        <p className="text-sm text-muted-foreground">
          Sync market data, manage universes, and preview timestamped OHLCV ranges.
        </p>
      </div>
      <DataWorkspace />
    </div>
  );
}
