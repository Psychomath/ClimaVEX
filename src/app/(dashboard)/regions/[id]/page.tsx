import Link from "next/link";
import { notFound } from "next/navigation";
import { ChevronLeft, Droplets, Sprout, Thermometer, Waves } from "lucide-react";
import { RiskMap } from "@/components/dashboard/RiskMapLoader";
import { RiskScoreCard } from "@/components/dashboard/RiskScoreCard";
import { FinancialImpactCard } from "@/components/dashboard/FinancialImpactCard";
import { DroughtForecastCard } from "@/components/dashboard/DroughtForecastCard";
import { ClimateScenarioChart } from "@/components/dashboard/ClimateScenarioChart";
import { Card, CardHeader } from "@/components/ui/Card";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { getRegion, getRegions } from "@/lib/data";
import { getRegionForecast, getScenarioProjections } from "@/lib/ml";
import { formatDate, formatHectares } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function RegionDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const [region, regions, projections, forecast] = await Promise.all([
    getRegion(id),
    getRegions(),
    getScenarioProjections(),
    getRegionForecast(id),
  ]);
  if (!region) notFound();

  return (
    <div className="flex flex-col gap-6">
      <Link
        href="/regions"
        className="flex w-fit items-center gap-1 text-xs font-medium text-ink-secondary hover:text-ink"
      >
        <ChevronLeft size={14} /> Back to regions
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-ink-muted">{region.district} · Turkey</p>
          <h1 className="mt-0.5 text-xl font-semibold text-ink">{region.name}</h1>
          <p className="mt-1 text-sm text-ink-muted">
            {region.crop} · {formatHectares(region.areaHa)} · Snapshot {formatDate(region.lastSnapshot)}
          </p>
        </div>
        <RiskBadge level={region.riskLevel} score={region.riskScore} />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.3fr_1fr]">
        <div className="rounded-xl border border-black/[0.08] bg-surface p-5 shadow-[0_1px_2px_rgba(11,11,11,0.04)]">
          <CardHeader
            title="Geographic risk dashboard"
            subtitle="Marker color reflects the latest region risk level"
          />
          <RiskMap regions={regions} selectedRegionId={region.id} zoom={9} height={340} />
        </div>
        <RiskScoreCard region={region} />
      </div>

      <Card>
        <CardHeader title="Climate indicators" subtitle="Latest satellite and station-based readings" />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <IndicatorTile icon={Droplets} label="Rainfall" value={`${region.climate.rainfallMm} mm`} />
          <IndicatorTile icon={Thermometer} label="Temperature" value={`${region.climate.temperatureC} °C`} />
          <IndicatorTile icon={Waves} label="Soil moisture" value={`${region.climate.soilMoisturePct}%`} />
          <IndicatorTile icon={Sprout} label="Vegetation (NDVI)" value={region.climate.vegetationIndex.toFixed(2)} />
          <IndicatorTile icon={Thermometer} label="Drought index" value={`${region.climate.droughtIndex}/100`} />
          <IndicatorTile icon={Waves} label="Flood exposure" value={`${region.climate.floodExposure}/100`} />
        </div>
      </Card>

      {forecast && <DroughtForecastCard forecast={forecast} />}

      <FinancialImpactCard region={region} />

      {projections && <ClimateScenarioChart projections={projections} regionId={region.id} />}

      <Card>
        <CardHeader title="Interpretation & recommended action" />
        <p className="text-sm text-ink-secondary">{region.interpretation}</p>
        <div className="mt-4 rounded-lg bg-brand-50 p-3.5">
          <p className="text-xs font-semibold text-brand-700">Recommended action</p>
          <p className="mt-1 text-sm text-ink">{region.recommendedAction}</p>
        </div>
      </Card>
    </div>
  );
}

function IndicatorTile({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Droplets;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-lg bg-page p-3">
      <Icon size={15} className="text-brand-600" />
      <p className="mt-2 text-[10px] font-medium text-ink-muted uppercase">{label}</p>
      <p className="mt-0.5 text-sm font-semibold tabular-nums text-ink">{value}</p>
    </div>
  );
}
