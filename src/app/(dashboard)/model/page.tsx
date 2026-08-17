import { AlertTriangle, CheckCircle2, Cpu, Layers, Target, Timer } from "lucide-react";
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
              Run <code className="rounded bg-page px-1.5 py-0.5 text-xs">python train_real.py</code> from{" "}
              <code className="rounded bg-page px-1.5 py-0.5 text-xs">ml-service/</code> to produce a
              training run, then reload this page.
            </p>
          </div>
        </Card>
      </div>
    );
  }

  const isReal = run.status === "REAL_DATA";
  const topFeatures = Object.entries(run.featureImportance).sort((a, b) => b[1] - a[1]);
  const maxImportance = topFeatures[0]?.[1] ?? 1;
  const cv = run.crossValidation;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-ink">Model training</h1>
        <p className="mt-1 text-sm text-ink-muted">
          XGBoost 5-level risk classifier — training run recorded {formatDateTime(run.trainedAt)}.
        </p>
      </div>

      {isReal ? (
        <Card className="flex items-start gap-3 border-[#a4e4d1] bg-[#edfaf6]">
          <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-brand-700" />
          <div>
            <p className="text-sm font-semibold text-brand-700">
              Real features, engineered labels — not real financial outcomes
            </p>
            <p className="mt-1 text-sm text-ink-secondary">{run.note}</p>
          </div>
        </Card>
      ) : (
        <Card className="flex items-start gap-3 border-[#f6d894] bg-[#fdf1d8]">
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[#a56a06]" />
          <div>
            <p className="text-sm font-semibold text-[#a56a06]">Synthetic placeholder data</p>
            <p className="mt-1 text-sm text-ink-secondary">{run.note}</p>
          </div>
        </Card>
      )}

      {run.missingClasses && run.missingClasses.length > 0 && (
        <Card className="flex items-start gap-3 border-[#f0aaaa] bg-[#fbe2e2]">
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[#d03b3b]" />
          <div>
            <p className="text-sm font-semibold text-[#d03b3b]">
              Risk level{run.missingClasses.length > 1 ? "s" : ""} {run.missingClasses.join(", ")} unseen in
              training data
            </p>
            <p className="mt-1 text-sm text-ink-secondary">
              Zero examples of {run.missingClasses.length > 1 ? "these levels" : "this level"} exist in the
              historical window used — the model has never seen what{" "}
              {run.missingClasses.length > 1 ? "they look" : "it looks"} like and cannot predict{" "}
              {run.missingClasses.length > 1 ? "them" : "it"}. Needs a longer time window, more regions, or
              a period that included an extreme event — not fixable by changing the model.
            </p>
          </div>
        </Card>
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label={cv ? "Cross-validated accuracy" : "Validation accuracy"}
          value={cv ? `${(cv.meanAccuracy * 100).toFixed(1)}%` : `${(run.finalValidationAccuracy * 100).toFixed(1)}%`}
          hint={cv ? `mean ± ${(cv.stdAccuracy * 100).toFixed(1)}% across 5 folds` : "Final boosting round"}
          icon={<Target size={15} />}
        />
        <StatCard
          label="Training samples"
          value={String(run.numSamples)}
          hint={`${run.numTrainSamples} train / ${run.numValidationSamples} validation (per split)`}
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

      {cv && (
        <Card>
          <CardHeader
            title="5-fold cross-validation"
            subtitle="The trustworthy accuracy estimate — a single train/val split is too small/noisy to trust alone with ~100 samples"
          />
          <div className="flex flex-col gap-2">
            {cv.foldAccuracies.map((acc, i) => (
              <div key={i} className="flex items-center gap-3">
                <span className="w-16 shrink-0 text-xs text-ink-secondary">Fold {i + 1}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-black/[0.06]">
                  <div
                    className="h-full rounded-full bg-[var(--color-series-1)]"
                    style={{ width: `${acc * 100}%` }}
                  />
                </div>
                <span className="w-14 shrink-0 text-right text-xs tabular-nums text-ink-muted">
                  {(acc * 100).toFixed(1)}%
                </span>
              </div>
            ))}
          </div>
          <p className="mt-4 text-xs text-ink-muted">
            Spread across folds ({(Math.min(...cv.foldAccuracies) * 100).toFixed(1)}%–
            {(Math.max(...cv.foldAccuracies) * 100).toFixed(1)}%)
            reflects how much the accuracy estimate moves just from which samples happened to be held out —
            with this little data, that spread is the honest picture, not noise to ignore.
          </p>
        </Card>
      )}

      <TrainingCurveCharts run={run} />
      <p className="-mt-4 text-xs text-ink-muted">
        These curves are from one illustrative train/val split (used for visualization only) — see the
        cross-validation card above for the number that actually generalizes.
      </p>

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
