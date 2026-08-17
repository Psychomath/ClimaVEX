import { AlertTriangle, ArrowRight } from "lucide-react";
import { Card } from "@/components/ui/Card";
import { formatTry, formatDateTime } from "@/lib/format";
import type { PortfolioAlert, Region } from "@/lib/types";

const SEVERITY_STYLE: Record<PortfolioAlert["severity"], { bg: string; border: string; icon: string; label: string }> = {
  critical: { bg: "#fbe2e2", border: "#f0aaaa", icon: "#d03b3b", label: "Critical" },
  warning: { bg: "#fdf1d8", border: "#f6d894", icon: "#a56a06", label: "Warning" },
};

function AlertCard({ alert, region }: { alert: PortfolioAlert; region?: Region }) {
  const style = SEVERITY_STYLE[alert.severity];

  return (
    <div className="rounded-lg p-3.5" style={{ backgroundColor: style.bg, border: `1px solid ${style.border}` }}>
      <div className="mb-1.5 flex items-center gap-2">
        <AlertTriangle size={14} style={{ color: style.icon }} />
        <span className="text-[11px] font-semibold tracking-wide uppercase" style={{ color: style.icon }}>
          {style.label} alert
        </span>
        <span className="ml-auto text-[11px] text-ink-muted">{formatDateTime(alert.timestamp)}</span>
      </div>
      <p className="text-sm font-medium text-ink">{alert.title}</p>
      <p className="mt-1 text-xs text-ink-secondary">{alert.description}</p>

      <div className="mt-3 grid grid-cols-2 gap-2">
        <div className="rounded-md bg-white/60 p-2">
          <p className="text-[10px] text-ink-muted uppercase">Affected loans</p>
          <p className="text-sm font-semibold text-ink">{alert.affectedLoans}</p>
        </div>
        <div className="rounded-md bg-white/60 p-2">
          <p className="text-[10px] text-ink-muted uppercase">Cluster exposure</p>
          <p className="text-sm font-semibold text-ink">{formatTry(alert.clusterExposureTry)}</p>
        </div>
      </div>

      <div className="mt-2 rounded-md bg-white/60 p-2">
        <p className="text-[10px] text-ink-muted uppercase">{alert.stressTestNote}</p>
        <p className="text-xs font-medium text-ink">
          Estimated default pressure +{alert.defaultRiskIncreasePct[0]}–{alert.defaultRiskIncreasePct[1]}%
        </p>
      </div>

      <button
        type="button"
        className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-md bg-ink py-2 text-xs font-medium text-white hover:opacity-90"
      >
        Escalate to risk officer
        <ArrowRight size={13} />
      </button>
      {region ? <p className="mt-2 text-[11px] text-ink-muted">Region: {region.name}</p> : null}
    </div>
  );
}

export function AlertPanel({ alerts, regions }: { alerts: PortfolioAlert[]; regions: Region[] }) {
  const regionById = new Map(regions.map((r) => [r.id, r]));

  return (
    <Card className="flex flex-col gap-3">
      <div className="mb-1 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-ink">Overnight alerts</h3>
        <span className="rounded-full bg-[#fbe2e2] px-2 py-0.5 text-[11px] font-medium text-[#d03b3b]">
          {alerts.length} active
        </span>
      </div>
      {alerts.map((alert) => (
        <AlertCard key={alert.id} alert={alert} region={regionById.get(alert.regionId)} />
      ))}
    </Card>
  );
}
