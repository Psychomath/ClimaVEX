import { Banknote, Gauge, MapPinned, ShieldAlert, Sparkles } from "lucide-react";
import { StatCard } from "@/components/ui/StatCard";
import { ActivityFeed } from "@/components/dashboard/ActivityFeed";
import { RiskMap } from "@/components/dashboard/RiskMapLoader";
import { RegionsTable } from "@/components/dashboard/RegionsTable";
import { getPortfolioSummary, getRegions } from "@/lib/data";
import { formatTry, formatNumber } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function DashboardPage() {
  const [regions, portfolio] = await Promise.all([getRegions(), getPortfolioSummary()]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="flex items-center gap-1.5 text-xs font-medium text-brand-700">
            <Sparkles size={13} /> Turkey agricultural finance coverage
          </p>
          <h1 className="mt-1 text-xl font-semibold text-ink">Climate risk command center</h1>
          <p className="mt-1 max-w-2xl text-sm text-ink-muted">
            Monitor drought, flood, soil, and yield volatility signals across financed agricultural
            regions using an AI-ready risk scoring engine.
          </p>
        </div>
        <button
          type="button"
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700"
        >
          Generate assessment
        </button>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Total exposure"
          value={formatTry(portfolio.totalExposureTry)}
          hint={portfolio.orgName}
          icon={<Banknote size={15} />}
        />
        <StatCard
          label="Weighted risk"
          value={portfolio.weightedRisk.toFixed(1)}
          hint="Exposure-adjusted score"
          icon={<Gauge size={15} />}
        />
        <StatCard
          label="Regions monitored"
          value={String(portfolio.regionsMonitored)}
          hint="Farms, districts, portfolios"
          icon={<MapPinned size={15} />}
        />
        <StatCard
          label="High risk regions"
          value={String(portfolio.highRiskRegions)}
          hint="Requires closer review"
          icon={<ShieldAlert size={15} />}
          tone="warning"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1.4fr_1fr]">
        <div className="rounded-xl border border-black/[0.08] bg-surface p-5 shadow-[0_1px_2px_rgba(11,11,11,0.04)]">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-ink">Geographic risk overview</h3>
              <p className="text-xs text-ink-muted">Marker color reflects the latest region risk level</p>
            </div>
            <span className="text-xs text-ink-muted">{formatNumber(portfolio.totalLoans)} loans</span>
          </div>
          <RiskMap regions={regions} height={360} />
        </div>
        <ActivityFeed />
      </div>

      <RegionsTable regions={regions} />
    </div>
  );
}
