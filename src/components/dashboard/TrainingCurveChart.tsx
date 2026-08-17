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
}: {
  active?: boolean;
  payload?: { dataKey: string; value: number; color: string }[];
  label?: number;
  valueFormatter: (v: number) => string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-black/[0.08] bg-surface px-3 py-2 text-xs shadow-md">
      <p className="mb-1.5 font-medium text-ink">Round {label}</p>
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
}: {
  title: string;
  subtitle: string;
  rounds: number[];
  train: number[];
  validation: number[];
  domain: [number, number];
  valueFormatter: (v: number) => string;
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
              content={<CurveTooltip valueFormatter={valueFormatter} />}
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

export function TrainingCurveCharts({ run }: { run: TrainingRun }) {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <Curve
        title="Loss curve"
        subtitle="Multiclass log loss per boosting round — lower is better"
        rounds={run.rounds}
        train={run.trainLoss}
        validation={run.validationLoss}
        domain={[0, "auto" as unknown as number]}
        valueFormatter={(v) => v.toFixed(2)}
      />
      <Curve
        title="Accuracy curve"
        subtitle="5-level risk classification accuracy per boosting round"
        rounds={run.rounds}
        train={run.trainAccuracy}
        validation={run.validationAccuracy}
        domain={[0, 1]}
        valueFormatter={(v) => `${Math.round(v * 100)}%`}
      />
    </div>
  );
}
