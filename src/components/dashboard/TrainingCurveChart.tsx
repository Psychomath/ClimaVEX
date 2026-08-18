"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, CardHeader } from "@/components/ui/Card";
import type { TrainingRun } from "@/lib/types";

const SERIES = [
  { key: "train", label: "Train", color: "var(--color-series-1)" },
  { key: "validation", label: "Validation", color: "var(--color-series-2)" },
] as const;

function CurveTooltip({
  active,
  payload,
  label,
  valueFormatter,
  xLabel,
}: {
  active?: boolean;
  payload?: { dataKey: string; value: number; color: string }[];
  label?: number;
  valueFormatter: (v: number) => string;
  xLabel: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-black/[0.08] bg-surface px-3 py-2 text-xs shadow-md">
      <p className="mb-1.5 font-medium text-ink">{xLabel} {label}</p>
      <div className="flex flex-col gap-1">
        {payload.map((entry) => {
          const series = SERIES.find((s) => s.key === entry.dataKey);
          return (
            <div key={entry.dataKey} className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
              <span className="text-ink-secondary">{series?.label ?? entry.dataKey}</span>
              <span className="ml-auto font-medium tabular-nums text-ink">{valueFormatter(entry.value)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Curve({
  title,
  subtitle,
  rounds,
  train,
  validation,
  domain,
  valueFormatter,
  xLabel,
}: {
  title: string;
  subtitle: string;
  rounds: number[];
  train: number[];
  validation: number[];
  domain: [number, number];
  valueFormatter: (v: number) => string;
  xLabel: string;
}) {
  const data = rounds.map((round, i) => ({ round, train: train[i], validation: validation[i] }));

  return (
    <Card>
      <CardHeader title={title} subtitle={subtitle} />
      <div className="h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 4, right: 12, left: -12, bottom: 0 }}>
            <CartesianGrid stroke="var(--color-gridline)" vertical={false} />
            <XAxis
              dataKey="round"
              stroke="var(--color-axis)"
              tick={{ fill: "var(--color-ink-muted)", fontSize: 11 }}
              tickLine={false}
              axisLine={{ stroke: "var(--color-gridline)" }}
            />
            <YAxis
              stroke="var(--color-axis)"
              tick={{ fill: "var(--color-ink-muted)", fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              width={40}
              domain={domain}
              allowDataOverflow={false}
              tickFormatter={valueFormatter}
            />
            <Tooltip
              content={<CurveTooltip valueFormatter={valueFormatter} xLabel={xLabel} />}
              cursor={{ stroke: "var(--color-axis)", strokeWidth: 1 }}
            />
            <Legend
              verticalAlign="top"
              height={28}
              iconType="line"
              iconSize={14}
              wrapperStyle={{ fontSize: 11, color: "var(--color-ink-secondary)" }}
            />
            {SERIES.map((s) => (
              <Line
                key={s.key}
                type="monotone"
                dataKey={s.key}
                name={s.label}
                stroke={s.color}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4 }}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

/** Both models now solve the same regression task, so there is one curve type
 * (error against training progress) rather than the old loss+accuracy pair.
 * Shown side by side because the shapes differ in a way that is the point:
 * the gradient-boosted model's validation error flattens, while the LSTM's
 * rises after its best epoch — the same overfitting the early-stopping rule
 * is there to catch. */
export function TrainingCurveCharts({ xgboost, lstm }: { xgboost: TrainingRun | null; lstm: TrainingRun | null }) {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      {xgboost && (
        <Curve
          title="XGBoost training curve"
          subtitle="Mean absolute error per boosting round, in standard deviations — lower is better"
          rounds={xgboost.rounds}
          train={xgboost.trainLoss}
          validation={xgboost.validationLoss}
          domain={[0, "auto" as unknown as number]}
          valueFormatter={(v) => v.toFixed(2)}
          xLabel="Round"
        />
      )}
      {lstm && (
        <Curve
          title="LSTM training curve"
          subtitle="Mean squared error per epoch — the validation rise after the best epoch is overfitting"
          rounds={lstm.rounds}
          train={lstm.trainLoss}
          validation={lstm.validationLoss}
          domain={[0, "auto" as unknown as number]}
          valueFormatter={(v) => v.toFixed(2)}
          xLabel="Epoch"
        />
      )}
    </div>
  );
}
