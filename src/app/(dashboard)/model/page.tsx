import { AlertTriangle, Cpu, Layers, Target, Timer } from "lucide-react";
import { StatCard } from "@/components/ui/StatCard";
import { Card, CardHeader } from "@/components/ui/Card";
import { TrainingCurveCharts } from "@/components/dashboard/TrainingCurveChart";
import { getLatestTrainingRun } from "@/lib/ml";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function ModelTrainingPage() {
  const run = await getLatestTrainingRun();

  if (!run) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-xl font-semibold text-ink">Model training</h1>
        <Card className="flex items-start gap-3">
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[#a56a06]" />
          <div>
            <p className="text-sm font-medium text-ink">No training run found yet</p>
            <p className="mt-1 text-sm text-ink-secondary">
              Run <code className="rounded bg-page px-1.5 py-0.5 text-xs">python train.py</code> from{" "}
              <code className="rounded bg-page px-1.5 py-0.5 text-xs">ml-service/</code> to produce a
              training run, then reload this page.
            </p>
          </div>
        </Card>
      </div>
    );
  }

  const topFeatures = Object.entries(run.featureImportance).sort((a, b) => b[1] - a[1]);
  const maxImportance = topFeatures[0]?.[1] ?? 1;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-ink">Model training</h1>
        <p className="mt-1 text-sm text-ink-muted">
          XGBoost 5-level risk classifier — training run recorded {formatDateTime(run.trainedAt)}.
        </p>
      </div>

      <Card className="flex items-start gap-3 border-[#f6d894] bg-[#fdf1d8]">
        <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[#a56a06]" />
        <div>
          <p className="text-sm font-semibold text-[#a56a06]">Synthetic placeholder data</p>
          <p className="mt-1 text-sm text-ink-secondary">{run.note}</p>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Validation accuracy"
          value={`${(run.finalValidationAccuracy * 100).toFixed(1)}%`}
          hint="Final boosting round"
          icon={<Target size={15} />}
        />
        <StatCard
          label="Training samples"
          value={String(run.numSamples)}
          hint={`${run.numTrainSamples} train / ${run.numValidationSamples} validation`}
          icon={<Layers size={15} />}
        />
        <StatCard
          label="Best iteration"
          value={String(run.bestIteration)}
          hint={`of ${run.rounds.length} rounds (early stopping)`}
          icon={<Timer size={15} />}
        />
        <StatCard
          label="Features"
          value={String(run.features.length)}
          hint={run.features.join(", ")}
          icon={<Cpu size={15} />}
        />
      </div>

      <TrainingCurveCharts run={run} />

      <Card>
        <CardHeader title="Feature importance" subtitle="Gain-based importance from the trained booster" />
        <div className="flex flex-col gap-2">
          {topFeatures.map(([feature, importance]) => (
            <div key={feature} className="flex items-center gap-3">
              <span className="w-40 shrink-0 text-xs text-ink-secondary">{feature}</span>
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-black/[0.06]">
                <div
                  className="h-full rounded-full bg-[var(--color-series-1)]"
                  style={{ width: `${(importance / maxImportance) * 100}%` }}
                />
              </div>
              <span className="w-12 shrink-0 text-right text-xs tabular-nums text-ink-muted">
                {importance.toFixed(1)}
              </span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
