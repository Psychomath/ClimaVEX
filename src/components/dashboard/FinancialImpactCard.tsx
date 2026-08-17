import { Card, CardHeader } from "@/components/ui/Card";
import { formatTry } from "@/lib/format";
import type { Region } from "@/lib/types";

export function FinancialImpactCard({ region }: { region: Region }) {
  return (
    <Card>
      <CardHeader title="Financial impact estimate" subtitle="Nominal-case view for the selected exposure" />
      <div className="grid grid-cols-3 gap-3">
        <div className="rounded-lg bg-page p-3">
          <p className="text-[10px] font-medium text-ink-muted uppercase">Exposure amount</p>
          <p className="mt-1 text-base font-semibold tabular-nums text-ink">{formatTry(region.exposureTry)}</p>
        </div>
        <div className="rounded-lg bg-page p-3">
          <p className="text-[10px] font-medium text-ink-muted uppercase">Expected climate impact</p>
          <p className="mt-1 text-base font-semibold tabular-nums text-[#b8461f]">
            {formatTry(region.expectedClimateImpactTry)}
          </p>
        </div>
        <div className="rounded-lg bg-page p-3">
          <p className="text-[10px] font-medium text-ink-muted uppercase">Capital buffer</p>
          <p className="mt-1 text-base font-semibold tabular-nums text-ink">
            {formatTry(region.capitalBufferTry)}
          </p>
        </div>
      </div>
    </Card>
  );
}
