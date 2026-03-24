"use client";

import { cn } from "@/lib/utils";

interface MetricCardProps {
  label: string;
  value: string;
  subtitle?: string;
  color?: "default" | "green" | "red" | "yellow" | "blue";
  size?: "sm" | "md";
}

export function MetricCard({ label, value, subtitle, color = "default", size = "md" }: MetricCardProps) {
  const colorClasses = {
    default: "text-foreground",
    green: "text-green-400",
    red: "text-red-400",
    yellow: "text-yellow-400",
    blue: "text-blue-400",
  };

  return (
    <div className="space-y-0.5">
      <p className="text-xs text-muted-foreground truncate">{label}</p>
      <p
        className={cn(
          "font-mono font-semibold",
          colorClasses[color],
          size === "sm" ? "text-sm" : "text-lg"
        )}
      >
        {value}
      </p>
      {subtitle && (
        <p className="text-xs text-muted-foreground">{subtitle}</p>
      )}
    </div>
  );
}
