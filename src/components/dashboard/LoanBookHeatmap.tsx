"use client";

import { useMemo, useState } from "react";
import { Card, CardHeader } from "@/components/ui/Card";
import { RISK_FILL, riskMeta } from "@/lib/risk";
import type { LoanCell, Region } from "@/lib/types";

export function LoanBookHeatmap({
  loanCells,
  regions,
  totalLoans,
}: {
  loanCells: LoanCell[];
  regions: Region[];
  totalLoans: number;
}) {
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const regionById = useMemo(() => new Map(regions.map((r) => [r.id, r])), [regions]);
  const hovered = loanCells.find((c) => c.id === hoveredId);
  const hoveredRegion = hovered ? regionById.get(hovered.regionId) : undefined;

  return (
    <Card>
      <CardHeader
        title="Loan book heat map"
        subtitle={`Heat-map view of ${totalLoans} active loans with overnight climate-risk status.`}
        action={
          hoveredRegion ? (
            <span className="text-xs text-ink-secondary">
              {hoveredRegion.name} · <span className="font-medium">{riskMeta(hoveredRegion.riskLevel).label}</span>
            </span>
          ) : (
            <span className="text-xs text-ink-muted">Hover a cell for details</span>
          )
        }
      />

      <div
        className="grid gap-[3px]"
        style={{ gridTemplateColumns: "repeat(34, minmax(0, 1fr))" }}
        role="img"
        aria-label="Loan book risk heat map"
      >
        {loanCells.map((cell) => {
          const region = regionById.get(cell.regionId);
          return (
            <button
              key={cell.id}
              type="button"
              onMouseEnter={() => setHoveredId(cell.id)}
              onMouseLeave={() => setHoveredId((id) => (id === cell.id ? null : id))}
              onFocus={() => setHoveredId(cell.id)}
              className="aspect-square rounded-[2px] transition-transform hover:scale-125 focus:scale-125 focus:outline-none"
              style={{ backgroundColor: RISK_FILL[cell.riskLevel] }}
              aria-label={`${region?.name ?? "Loan"} — ${riskMeta(cell.riskLevel).label} risk`}
              title={`${region?.name ?? "Loan"} — ${riskMeta(cell.riskLevel).label} risk`}
            />
          );
        })}
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-black/[0.06] pt-3">
        {([1, 2, 3, 4, 5] as const).map((level) => (
          <div key={level} className="flex items-center gap-1.5 text-xs text-ink-secondary">
            <span className="h-2.5 w-2.5 rounded-[2px]" style={{ backgroundColor: RISK_FILL[level] }} />
            {riskMeta(level).label}
          </div>
        ))}
      </div>
    </Card>
  );
}
