import { ArrowUpRight } from "lucide-react";
import { Card } from "@/components/ui/Card";
import { RiskBadge } from "@/components/ui/RiskBadge";
import type { Region } from "@/lib/types";
import { riskMeta } from "@/lib/risk";

const SUB_SCORE_LABELS: { key: keyof Region["subScores"]; label: string }[] = [
  { key: "drought", label: "Drought" },
  { key: "flood", label: "Flood" },
  { key: "soil", label: "Soil" },
  { key: "yield", label: "Yield" },
];

export function RiskScoreCard({ region }: { region: Region }) {
  const meta = riskMeta(region.riskLevel);

  return (
    <Card>
      <div className="mb-4 flex items-start justify-between">
        <div>
          <p className="text-sm font-semibold text-ink">Current risk score</p>
          <p className="text-xs text-ink-muted">AI-ready risk scoring engine</p>
        </div>
        <RiskBadge level={region.riskLevel} />
      </div>

      <div className="flex items-end gap-3">
        <span className="text-4xl font-semibold tabular-nums text-ink">{region.riskScore}</span>
        <span className="mb-1 text-sm text-ink-muted">/ 100</span>
        <span className="mb-1.5 ml-auto flex h-7 w-7 items-center justify-center rounded-full bg-brand-50 text-brand-700">
          <ArrowUpRight size={15} />
        </span>
      </div>

      <p className="mt-1 mb-3 text-xs text-ink-muted">Latest institutional risk assessment</p>

      <div className="h-2 w-full overflow-hidden rounded-full bg-black/[0.06]">
        <div
          className="h-full rounded-full transition-[width]"
          style={{ width: `${region.riskScore}%`, backgroundColor: meta.color }}
        />
      </div>

      <div className="mt-5 grid grid-cols-4 gap-2">
        {SUB_SCORE_LABELS.map(({ key, label }) => (
          <div key={key} className="rounded-lg bg-page p-2.5">
            <p className="text-[10px] font-medium tracking-wide text-ink-muted uppercase">{label}</p>
            <p className="mt-1 text-lg font-semibold tabular-nums text-ink">{region.subScores[key]}</p>
          </div>
        ))}
      </div>
    </Card>
  );
}
