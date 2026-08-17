import type { ReactNode } from "react";
import { Card } from "./Card";
import { cn } from "@/lib/cn";

export function StatCard({
  label,
  value,
  hint,
  icon,
  tone = "default",
}: {
  label: string;
  value: string;
  hint?: string;
  icon?: ReactNode;
  tone?: "default" | "warning";
}) {
  return (
    <Card className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-ink-muted">{label}</span>
        {icon ? (
          <span
            className={cn(
              "flex h-7 w-7 items-center justify-center rounded-lg",
              tone === "warning" ? "bg-[#fbe6dc] text-[#b8461f]" : "bg-brand-50 text-brand-700",
            )}
          >
            {icon}
          </span>
        ) : null}
      </div>
      <span className="text-2xl font-semibold tabular-nums text-ink">{value}</span>
      {hint ? <span className="text-xs text-ink-muted">{hint}</span> : null}
    </Card>
  );
}
