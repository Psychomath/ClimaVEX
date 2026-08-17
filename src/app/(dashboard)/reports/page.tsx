import Link from "next/link";
import { FileText, ChevronRight } from "lucide-react";
import { Card, CardHeader } from "@/components/ui/Card";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { getRegions, getReports } from "@/lib/data";
import { formatDate } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function ReportsPage() {
  const [reports, regions] = await Promise.all([getReports(), getRegions()]);
  const regionById = new Map(regions.map((r) => [r.id, r]));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-ink">Reports</h1>
          <p className="mt-1 text-sm text-ink-muted">
            Printable institutional summaries for credit committees, underwriting teams, and public
            programs.
          </p>
        </div>
        <button
          type="button"
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700"
        >
          Generate bank risk report
        </button>
      </div>

      <Card padded={false}>
        <div className="p-5 pb-0">
          <CardHeader title="Agricultural Climate Risk Reports" subtitle={`${reports.length} reports available`} />
        </div>
        <ul>
          {reports.map((report) => {
            const region = regionById.get(report.regionId);
            if (!region) return null;
            return (
              <li key={report.id} className="border-b border-black/[0.04] last:border-0">
                <Link
                  href={`/reports/${report.id}`}
                  className="flex items-center gap-4 px-5 py-4 hover:bg-black/[0.015]"
                >
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
                    <FileText size={16} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-ink">{region.name}</p>
                    <p className="text-xs text-ink-muted">
                      Generated {formatDate(report.generatedAt)} · {report.preparedFor}
                    </p>
                  </div>
                  <RiskBadge level={region.riskLevel} score={region.riskScore} size="sm" />
                  <ChevronRight size={15} className="text-ink-muted" />
                </Link>
              </li>
            );
          })}
        </ul>
      </Card>
    </div>
  );
}
