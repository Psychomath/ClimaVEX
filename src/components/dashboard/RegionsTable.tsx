import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { Card, CardHeader } from "@/components/ui/Card";
import { RiskBadge } from "@/components/ui/RiskBadge";
import type { Region } from "@/lib/types";
import { formatDate, formatHectares } from "@/lib/format";

const TYPE_LABEL: Record<string, string> = {
  farm: "Farm",
  district: "District",
  portfolio: "Portfolio",
};

export function RegionsTable({ regions }: { regions: Region[] }) {
  return (
    <Card padded={false}>
      <div className="p-5 pb-0">
        <CardHeader
          title="Region management"
          subtitle="Monitored farms, districts, and portfolio geographies with their latest climate and financial signals."
        />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead>
            <tr className="border-b border-black/[0.08] text-xs text-ink-muted">
              <th className="px-5 py-3 font-medium">Region</th>
              <th className="px-3 py-3 font-medium">Type</th>
              <th className="px-3 py-3 font-medium">Crop</th>
              <th className="px-3 py-3 font-medium">Area</th>
              <th className="px-3 py-3 font-medium">Latest risk</th>
              <th className="px-3 py-3 font-medium">Climate snapshot</th>
              <th className="px-5 py-3" />
            </tr>
          </thead>
          <tbody>
            {regions.map((region) => (
              <tr key={region.id} className="border-b border-black/[0.04] last:border-0 hover:bg-black/[0.015]">
                <td className="px-5 py-3">
                  <p className="font-medium text-ink">{region.name}</p>
                  <p className="text-xs text-ink-muted">{region.district}</p>
                </td>
                <td className="px-3 py-3 text-ink-secondary">{TYPE_LABEL[region.type]}</td>
                <td className="px-3 py-3 text-ink-secondary">{region.crop}</td>
                <td className="px-3 py-3 text-ink-secondary tabular-nums">{formatHectares(region.areaHa)}</td>
                <td className="px-3 py-3">
                  <RiskBadge level={region.riskLevel} score={region.riskScore} size="sm" />
                </td>
                <td className="px-3 py-3 text-ink-secondary tabular-nums">{formatDate(region.lastSnapshot)}</td>
                <td className="px-5 py-3 text-right">
                  <Link
                    href={`/regions/${region.id}`}
                    className="inline-flex items-center gap-0.5 text-xs font-medium text-brand-700 hover:underline"
                  >
                    View <ChevronRight size={13} />
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
