import Link from "next/link";
import { notFound } from "next/navigation";
import { ChevronLeft, Droplets, Sprout, Thermometer, Waves } from "lucide-react";
import { Card } from "@/components/ui/Card";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { ClimaVexMark } from "@/components/ui/ClimaVexLogo";
import { PrintButton } from "@/components/ui/PrintButton";
import { REPORTS, getRegion, getReport } from "@/lib/mock-data";
import { formatDate, formatHectares } from "@/lib/format";

export function generateStaticParams() {
  return REPORTS.map((report) => ({ id: report.id }));
}

export default async function ReportDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const report = getReport(id);
  const region = report ? getRegion(report.regionId) : undefined;
  if (!report || !region) notFound();

  return (
    <div className="flex flex-col gap-4">
      <div className="no-print flex items-center justify-between">
        <Link
          href="/reports"
          className="flex w-fit items-center gap-1 text-xs font-medium text-ink-secondary hover:text-ink"
        >
          <ChevronLeft size={14} /> Back to reports
        </Link>
        <PrintButton />
      </div>

      <Card className="mx-auto w-full max-w-3xl">
        <div className="mb-6 flex items-center justify-between border-b border-black/[0.08] pb-4">
          <div className="flex items-center gap-2">
            <ClimaVexMark size={22} />
            <span className="text-xs font-semibold tracking-wide text-ink-secondary uppercase">
              ClimaVex Climate Finance Intelligence
            </span>
          </div>
          <span className="text-xs text-ink-muted">Generated {formatDate(report.generatedAt)}</span>
        </div>

        <h1 className="text-lg font-semibold text-ink">{report.title}</h1>
        <p className="mt-1 text-xs text-ink-muted">
          A printable institutional summary for credit committees, underwriting teams, and public
          programs.
        </p>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-page p-4">
          <div>
            <p className="text-sm font-semibold text-ink">{region.name}</p>
            <p className="text-xs text-ink-muted">
              {region.crop} · {formatHectares(region.areaHa)} · {region.district}
            </p>
          </div>
          <div className="text-right">
            <RiskBadge level={region.riskLevel} />
            <p className="mt-1 text-xs text-ink-muted">Risk score</p>
            <p className="text-lg font-semibold tabular-nums text-ink">{region.riskScore} / 100</p>
          </div>
        </div>

        <h2 className="mt-6 mb-2 text-xs font-semibold tracking-wide text-ink-secondary uppercase">
          Climate indicators
        </h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <ReportIndicator icon={Droplets} label="Rainfall" value={`${region.climate.rainfallMm} mm`} />
          <ReportIndicator icon={Thermometer} label="Temperature" value={`${region.climate.temperatureC} °C`} />
          <ReportIndicator icon={Waves} label="Soil moisture" value={`${region.climate.soilMoisturePct}%`} />
          <ReportIndicator
            icon={Sprout}
            label="Vegetation index"
            value={region.climate.vegetationIndex.toFixed(2)}
          />
          <ReportIndicator icon={Thermometer} label="Drought index" value={`${region.climate.droughtIndex}/100`} />
          <ReportIndicator icon={Waves} label="Flood exposure" value={`${region.climate.floodExposure}/100`} />
        </div>

        <h2 className="mt-6 mb-2 text-xs font-semibold tracking-wide text-ink-secondary uppercase">
          Interpretation
        </h2>
        <p className="text-sm text-ink-secondary">{region.interpretation}</p>

        <h2 className="mt-6 mb-2 text-xs font-semibold tracking-wide text-ink-secondary uppercase">
          Recommended action
        </h2>
        <p className="rounded-lg bg-brand-50 p-3.5 text-sm text-ink">{region.recommendedAction}</p>

        <p className="mt-8 border-t border-black/[0.08] pt-4 text-[11px] text-ink-muted">
          Prepared for {report.preparedFor} by ClimaVex — AI-ready climate risk scoring for agricultural
          finance. This is a demo report generated from sample data.
        </p>
      </Card>
    </div>
  );
}

function ReportIndicator({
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
      <Icon size={14} className="text-brand-600" />
      <p className="mt-1.5 text-[10px] font-medium text-ink-muted uppercase">{label}</p>
      <p className="text-sm font-semibold tabular-nums text-ink">{value}</p>
    </div>
  );
}
