import { AlertTriangle, CheckCircle2, Cpu, GitCompare, Layers, Target, TrendingUp } from "lucide-react";
import { StatCard } from "@/components/ui/StatCard";
import { Card, CardHeader } from "@/components/ui/Card";
import { TrainingCurveCharts } from "@/components/dashboard/TrainingCurveChart";
import { getEventValidation, getLstmRun, getXgboostRun } from "@/lib/ml";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";

const signed = (value: number) => `${value >= 0 ? "+" : ""}${value.toFixed(3)}`;

export default async function ModelTrainingPage() {
  const [xgboost, lstm, validation] = await Promise.all([
    getXgboostRun(),
    getLstmRun(),
    getEventValidation(),
  ]);

  if (!xgboost) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-xl font-semibold text-ink">Model training</h1>
        <Card className="flex items-start gap-3">
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[#a56a06]" />
          <div>
            <p className="text-sm font-medium text-ink">No training run found yet</p>
            <p className="mt-1 text-sm text-ink-secondary">
              Run <code className="rounded bg-page px-1.5 py-0.5 text-xs">python train_xgb.py</code> from{" "}
              <code className="rounded bg-page px-1.5 py-0.5 text-xs">ml-service/</code> to produce a
              training run, then reload this page.
            </p>
          </div>
        </Card>
      </div>
    );
  }

  const test = xgboost.test;
  const shapFeatures = xgboost.shapTopFeatures ?? [];
  const maxShap = shapFeatures[0]?.meanAbsShap ?? 1;
  const shapByLag = Object.entries(xgboost.shapByLag ?? {});
  const maxLagShap = Math.max(...shapByLag.map(([, v]) => v), 1);

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-ink">Model training</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Drought forecast — one-month-ahead root-zone (7–28 cm) soil-moisture anomaly. Trained {formatDateTime(xgboost.trainedAt)}.
        </p>
      </div>

      <Card className="flex items-start gap-3 border-[#a4e4d1] bg-[#edfaf6]">
        <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-brand-700" />
        <div>
          <p className="text-sm font-semibold text-brand-700">
            Real measurements in, real measurement out
          </p>
          <p className="mt-1 text-sm text-ink-secondary">{xgboost.taskDescription}</p>
          <p className="mt-2 text-sm text-ink-secondary">{xgboost.note}</p>
        </div>
      </Card>

      <Card className="flex items-start gap-3 border-[#f6d894] bg-[#fdf1d8]">
        <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[#a56a06]" />
        <div>
          <p className="text-sm font-semibold text-[#a56a06]">
            The model does not forecast the risk score — that was measured and rejected
          </p>
          <p className="mt-1 text-sm text-ink-secondary">
            Forecasting next month&apos;s risk level was tried first and has effectively no skill
            (R&sup2; of a few hundredths). The index is driven at its extremes by heat and rainfall
            anomalies, which
            carry almost no month-to-month memory — that is the weather-predictability limit, not a
            tuning problem. Soil moisture is the one variable here with real physical memory, so it is
            the one thing worth forecasting. The dashboard&apos;s risk scores are a deterministic index
            computed from measurements, with no model in the path.
          </p>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Skill over persistence"
          value={signed(test.r2VsPersistence)}
          hint="R² against &ldquo;next month looks like this month&rdquo; — the hard baseline"
          icon={<Target size={15} />}
        />
        <StatCard
          label="Skill over climatology"
          value={signed(test.r2VsClimatology)}
          hint="R² against the seasonal normal — the easy baseline"
          icon={<TrendingUp size={15} />}
        />
        <StatCard
          label="Training samples"
          value={String(xgboost.numSamples)}
          hint={`${xgboost.numRegions ?? 18} regions · ${xgboost.numTrainSamples} train / ${xgboost.numValidationSamples} val / ${xgboost.numTestSamples} test`}
          icon={<Layers size={15} />}
        />
        <StatCard
          label="Features"
          value={String(xgboost.features?.length ?? 0)}
          hint={`${xgboost.sequenceLength} months of weather and soil water + cumulative agronomic totals`}
          icon={<Cpu size={15} />}
        />
      </div>

      <Card>
        <CardHeader
          title="Held-out test performance"
          subtitle="Scored once, on months later than everything the model was trained or tuned on"
        />
        <div className="grid grid-cols-1 gap-x-8 gap-y-3 sm:grid-cols-2">
          {[
            ["Model error (MAE)", `${test.mae.toFixed(3)} σ`, "How far off the forecast is, in standard deviations"],
            ["Climatology error", `${test.climatologyMae.toFixed(3)} σ`, "Predicting a perfectly normal month"],
            ["Persistence error", `${test.persistenceMae.toFixed(3)} σ`, "Predicting this month's anomaly continues"],
            ["Correlation", signed(test.correlation), "Predicted vs observed anomaly"],
          ].map(([label, value, hint]) => (
            <div key={label} className="flex flex-col border-b border-black/[0.05] pb-3 last:border-0">
              <div className="flex items-baseline justify-between gap-3">
                <span className="text-sm text-ink-secondary">{label}</span>
                <span className="text-sm font-semibold tabular-nums text-ink">{value}</span>
              </div>
              <span className="mt-0.5 text-xs text-ink-muted">{hint}</span>
            </div>
          ))}
        </div>
        <p className="mt-4 text-xs text-ink-muted">
          Both baselines are reported because beating only one proves nothing. Soil moisture is
          autocorrelated, so a model that beats climatology but not persistence has only rediscovered
          that fact. The target is the root zone (7–28 cm), where crops draw water: it carries more
          memory than the 0–7 cm surface layer, which roughly doubled skill over climatology and leaves
          some skill at two months — see{" "}
          <code className="rounded bg-page px-1 py-0.5">experiments/root_zone_target.py</code>.
        </p>
      </Card>

      {lstm?.comparisonWithXgboost && (
        <Card>
          <CardHeader
            title="Does sequence structure help?"
            subtitle="LSTM and XGBoost given identical features, splits and baselines — the only difference is whether month order is visible to the model"
          />
          <div className="flex flex-col gap-3">
            {[
              ["XGBoost — 6 months flattened into columns", lstm.comparisonWithXgboost.xgboostR2VsPersistence],
              ["LSTM — 6 months as an ordered sequence", lstm.comparisonWithXgboost.lstmR2VsPersistence],
            ].map(([label, value]) => (
              <div key={label as string} className="flex items-center gap-3">
                <span className="w-64 shrink-0 text-xs text-ink-secondary">{label}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-black/[0.06]">
                  <div
                    className="h-full rounded-full bg-[var(--color-series-1)]"
                    style={{ width: `${Math.max(0, (value as number)) * 100}%` }}
                  />
                </div>
                <span className="w-16 shrink-0 text-right text-xs tabular-nums text-ink-muted">
                  {signed(value as number)}
                </span>
              </div>
            ))}
          </div>
          <div className="mt-4 flex items-start gap-2 rounded-lg bg-page px-3 py-2.5">
            <GitCompare size={15} className="mt-0.5 shrink-0 text-ink-muted" />
            <p className="text-xs text-ink-secondary">
              Difference: <strong className="tabular-nums">{signed(lstm.comparisonWithXgboost.delta)}</strong>.
              The LSTM has {lstm.architecture?.parameters.toLocaleString()} parameters against{" "}
              {lstm.numTrainSamples} training samples.{" "}
              {lstm.comparisonWithXgboost.delta > 0.03
                ? "On this test year it scores higher than the tree model. The deployed forecast still uses XGBoost: that choice was made before this result was seen, and switching on a test-set score would leak the test year into model selection. XGBoost's TreeSHAP attributions are also exact, which a lending report needs. Whether to switch belongs to the next validation cycle."
                : "It does not meaningfully beat the tree model, so the deployed forecast uses XGBoost — it trains in seconds and its TreeSHAP attributions are exact."}{" "}
              The sequence model was built to answer this question rather than to assume it.
            </p>
          </div>
        </Card>
      )}

      <TrainingCurveCharts xgboost={xgboost} lstm={lstm} />

      {shapFeatures.length > 0 && (
        <Card>
          <CardHeader
            title="SHAP feature attribution"
            subtitle="Mean |SHAP| across the test set — exact TreeSHAP values, not an approximation"
          />
          <div className="flex flex-col gap-2">
            {shapFeatures.slice(0, 10).map(({ feature, meanAbsShap }) => (
              <div key={feature} className="flex items-center gap-3">
                <span className="w-56 shrink-0 truncate text-xs text-ink-secondary" title={feature}>
                  {feature}
                </span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-black/[0.06]">
                  <div
                    className="h-full rounded-full bg-[var(--color-series-1)]"
                    style={{ width: `${(meanAbsShap / maxShap) * 100}%` }}
                  />
                </div>
                <span className="w-14 shrink-0 text-right text-xs tabular-nums text-ink-muted">
                  {meanAbsShap.toFixed(3)}
                </span>
              </div>
            ))}
          </div>
          <p className="mt-4 text-xs text-ink-muted">
            The top driver is last month&apos;s rainfall anomaly, which is what the physics predicts:
            soil moisture integrates recent precipitation. An attribution ranking that disagreed with
            the physics would be a reason to distrust the model.
          </p>
        </Card>
      )}

      {shapByLag.length > 0 && (
        <Card>
          <CardHeader
            title="How far back does the model look?"
            subtitle="Total attribution by month offset — t−1 is the most recent observed month"
          />
          <div className="flex flex-col gap-2">
            {shapByLag
              .sort(([a], [b]) => (a === "cumulative" ? 1 : b === "cumulative" ? -1 : a.localeCompare(b)))
              .map(([lag, value]) => (
                <div key={lag} className="flex items-center gap-3">
                  <span className="w-28 shrink-0 text-xs text-ink-secondary">
                    {lag === "cumulative" ? "cumulative" : lag.replace("t_minus_", "t−")}
                  </span>
                  <div className="h-2 flex-1 overflow-hidden rounded-full bg-black/[0.06]">
                    <div
                      className="h-full rounded-full bg-[var(--color-series-2)]"
                      style={{ width: `${(value / maxLagShap) * 100}%` }}
                    />
                  </div>
                  <span className="w-14 shrink-0 text-right text-xs tabular-nums text-ink-muted">
                    {value.toFixed(3)}
                  </span>
                </div>
              ))}
          </div>
        </Card>
      )}

      {validation && (
        <Card>
          <CardHeader
            title="Backtest against real climate events"
            subtitle="Does the index actually respond when documented droughts and floods happened?"
          />
          <div className="mb-4 flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <span className="text-2xl font-semibold tabular-nums text-ink">
              {(validation.overallHitRate * 100).toFixed(0)}%
            </span>
            <span className="text-sm text-ink-secondary">
              of {validation.totalChecked} event region-months flagged, against a{" "}
              {(validation.chanceLevel * 100).toFixed(0)}% chance level
            </span>
          </div>
          <div className="flex flex-col gap-2">
            {validation.events.map((event) => (
              <div key={event.name} className="flex items-center gap-3">
                <span className="w-72 shrink-0 truncate text-xs text-ink-secondary" title={event.name}>
                  {event.name}
                  {event.approximateLocation && " *"}
                </span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-black/[0.06]">
                  <div
                    className="h-full rounded-full bg-[var(--color-series-3)]"
                    style={{ width: `${event.hitRate * 100}%` }}
                  />
                </div>
                <span className="w-16 shrink-0 text-right text-xs tabular-nums text-ink-muted">
                  {event.hits}/{event.checked}
                </span>
              </div>
            ))}
          </div>
          <ul className="mt-4 flex flex-col gap-1.5">
            {validation.caveats.map((caveat) => (
              <li key={caveat} className="flex gap-2 text-xs text-ink-muted">
                <span aria-hidden>·</span>
                <span>{caveat}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
