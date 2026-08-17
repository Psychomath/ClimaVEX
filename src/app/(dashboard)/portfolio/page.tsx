import { Banknote, Gauge, MapPinned, ShieldAlert } from "lucide-react";
import { StatCard } from "@/components/ui/StatCard";
import { LoanBookHeatmap } from "@/components/dashboard/LoanBookHeatmap";
import { AlertPanel } from "@/components/dashboard/AlertPanel";
import { ScenarioChart } from "@/components/dashboard/ScenarioChart";
import { PORTFOLIO_SUMMARY } from "@/lib/mock-data";
import { formatTry } from "@/lib/format";

export default function PortfolioPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-ink">Portfolio risk overview</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Exposure-weighted climate risk view for agricultural lending, insurance, and public guarantee
          portfolios.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Total exposure"
          value={formatTry(PORTFOLIO_SUMMARY.totalExposureTry)}
          hint={PORTFOLIO_SUMMARY.orgName}
          icon={<Banknote size={15} />}
        />
        <StatCard
          label="Weighted risk"
          value={PORTFOLIO_SUMMARY.weightedRisk.toFixed(1)}
          hint="Exposure-adjusted score"
          icon={<Gauge size={15} />}
        />
        <StatCard
          label="Regions monitored"
          value={String(PORTFOLIO_SUMMARY.regionsMonitored)}
          hint="Farms, districts, portfolios"
          icon={<MapPinned size={15} />}
        />
        <StatCard
          label="High risk regions"
          value={String(PORTFOLIO_SUMMARY.highRiskRegions)}
          hint="Requires closer review"
          icon={<ShieldAlert size={15} />}
          tone="warning"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1.5fr_1fr]">
        <LoanBookHeatmap />
        <AlertPanel />
      </div>

      <ScenarioChart />
    </div>
  );
}
