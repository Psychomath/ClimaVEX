import { RiskMap } from "@/components/dashboard/RiskMapLoader";
import { RegionsTable } from "@/components/dashboard/RegionsTable";
import { getRegions } from "@/lib/data";

export const dynamic = "force-dynamic";

export default async function RegionsPage() {
  const regions = await getRegions();

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-ink">Region management</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Review monitored geographies with their latest climate and portfolio signals.
        </p>
      </div>

      <div className="rounded-xl border border-black/[0.08] bg-surface p-5 shadow-[0_1px_2px_rgba(11,11,11,0.04)]">
        <RiskMap regions={regions} height={380} />
      </div>

      <RegionsTable regions={regions} />
    </div>
  );
}
