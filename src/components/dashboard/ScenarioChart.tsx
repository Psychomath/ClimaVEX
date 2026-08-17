"use client";

import { useId, useState } from "react";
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
import type { ScenarioPoint } from "@/lib/types";

const SERIES = [
  { key: "baseline", label: "Baseline", color: "var(--color-series-1)" },
  { key: "drySeasonStress", label: "Dry season stress", color: "var(--color-series-2)" },
  { key: "floodShock", label: "Flood shock", color: "var(--color-series-3)" },
  { key: "mitigation", label: "Mitigation scenario", color: "var(--color-series-4)" },
] as const;

function ScenarioTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: { dataKey: string; value: number; color: string }[];
  label?: number;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-black/[0.08] bg-surface px-3 py-2 text-xs shadow-md">
      <p className="mb-1.5 font-medium text-ink">Month {label}</p>
      <div className="flex flex-col gap-1">
        {payload.map((entry) => {
          const series = SERIES.find((s) => s.key === entry.dataKey);
          return (
            <div key={entry.dataKey} className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
              <span className="text-ink-secondary">{series?.label ?? entry.dataKey}</span>
              <span className="ml-auto font-medium tabular-nums text-ink">{entry.value}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ScenarioChart({ data }: { data: ScenarioPoint[] }) {
  const [showTable, setShowTable] = useState(false);
  const gradientId = useId();

  return (
    <Card>
      <CardHeader
        title="2030-2050 scenario projection"
        subtitle="12-month forecast paths for credit and insurance underwriting review"
        action={
          <button
            type="button"
            onClick={() => setShowTable((v) => !v)}
            className="text-xs font-medium text-brand-700 hover:underline"
          >
            {showTable ? "View chart" : "View as table"}
          </button>
        }
      />

      {showTable ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-black/[0.08] text-ink-muted">
                <th className="py-2 pr-4 font-medium">Month</th>
                {SERIES.map((s) => (
                  <th key={s.key} className="py-2 pr-4 font-medium">
                    {s.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.filter((_, i) => i % 3 === 0).map((row) => (
                <tr key={row.month} className="border-b border-black/[0.04] text-ink">
                  <td className="py-2 pr-4 tabular-nums">{row.month}</td>
                  <td className="py-2 pr-4 tabular-nums">{row.baseline}</td>
                  <td className="py-2 pr-4 tabular-nums">{row.drySeasonStress}</td>
                  <td className="py-2 pr-4 tabular-nums">{row.floodShock}</td>
                  <td className="py-2 pr-4 tabular-nums">{row.mitigation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="h-64 w-full" id={gradientId}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 4, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="var(--color-gridline)" vertical={false} />
              <XAxis
                dataKey="month"
                tickFormatter={(m) => `Ay ${m}`}
                stroke="var(--color-axis)"
                tick={{ fill: "var(--color-ink-muted)", fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: "var(--color-gridline)" }}
                interval={2}
              />
              <YAxis
                stroke="var(--color-axis)"
                tick={{ fill: "var(--color-ink-muted)", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                width={32}
                domain={[0, 100]}
                ticks={[0, 25, 50, 75, 100]}
                allowDataOverflow={false}
              />
              <Tooltip content={<ScenarioTooltip />} cursor={{ stroke: "var(--color-axis)", strokeWidth: 1 }} />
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
      )}
    </Card>
  );
}
