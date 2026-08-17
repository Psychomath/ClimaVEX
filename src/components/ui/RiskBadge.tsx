import type { RiskLevel } from "@/lib/types";
import { riskMeta } from "@/lib/risk";
import { cn } from "@/lib/cn";

export function RiskBadge({
  level,
  score,
  size = "md",
}: {
  level: RiskLevel;
  score?: number;
  size?: "sm" | "md";
}) {
  const meta = riskMeta(level);
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full font-medium ring-1 ring-inset",
        size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs",
      )}
      style={{ backgroundColor: meta.bg, color: meta.color, boxShadow: `inset 0 0 0 1px ${meta.ring}` }}
    >
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: meta.color }} />
      {meta.label}
      {typeof score === "number" ? <span className="opacity-70">{Math.round(score)}</span> : null}
    </span>
  );
}
