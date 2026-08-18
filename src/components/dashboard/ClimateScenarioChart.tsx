"use client";

import { useState } from "react";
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
import type { ScenarioProjections } from "@/lib/types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Ordered so the legend reads as an escalation: today, then each pathway at
 * each horizon. Colours follow the dataviz palette's categorical ramp; the
 * baseline is deliberately the neutral first series so the projections read as
 * departures from it. */
const SERIES = [
  { key: "baseline", label: "Today (2018–2026)", color: "var(--color-series-1)" },
  { key: "ssp2_4_5|2030", label: "SSP2-4.5 · 2030", color: "var(--color-series-2)" },
  { key: "ssp5_8_5|2030", label: "SSP5-8.5 · 2030", color: "var(--color-series-3)" },
  { key: "ssp2_4_5|2050", label: "SSP2-4.5 · 2050", color: "var(--color-series-4)" },
  { key: "ssp5_8_5|2050", label: "SSP5-8.5 · 2050", color: "var(--color-series-5)" },
] as const;

function ScenarioTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: { dataKey: string; value: number; color: string }[];
  label?: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-black/[0.08] bg-surface px-3 py-2 text-xs shadow-md">
      <p className="mb-1.5 font-medium text-ink">{label}</p>
      <div className="flex flex-col gap-1">
        {payload.map((entry) => (
          <div key={entry.dataKey} className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
            <span className="text-ink-secondary">
              {SERIES.find((s) => s.key === entry.dataKey)?.label ?? entry.dataKey}
            </span>
            <span className="ml-auto font-medium tabular-nums text-ink">{entry.value?.toFixed(1)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ClimateScenarioChart({
  projections,
  regionId,
}: {
  projections: ScenarioProjections;
  regionId: string;
}) {
  const [showTable, setShowTable] = useState(false);

  const data = MONTHS.map((name, index) => {
    const month = String(index + 1);
    const row: Record<string, string | number> = { month: name };
    for (const series of SERIES) {
      const value = projections.series[series.key]?.[regionId]?.[month];
      if (value !== undefined) row[series.key] = value;
    }
    return row;
  });

  const available = SERIES.filter((series) => data.some((row) => row[series.key] !== undefined));

  return (
    <Card>
      <CardHeader
        title="Climate scenario projection"
        subtitle={`Monthly climate risk index under ${projections.model}, bias-corrected against the observed ${projections.baselinePeriod.split(" ")[0]} baseline`}
        action={
          <button
            type="button"
            onClick={() => setShowTable((value) => !value)}
            className="rounded-md border border-black/[0.08] px-2.5 py-1 text-xs font-medium text-ink-secondary hover:bg-page"
          >
            {showTable ? "View as chart" : "View as table"}
          </button>
        }
      />

      {showTable ? (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-black/[0.08] text-left text-ink-muted">
                <th className="py-2 pr-3 font-medium">Month</th>
                {available.map((series) => (
                  <th key={series.key} className="py-2 pr-3 font-medium">
                    {series.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.map((row) => (
                <tr key={row.month as string} className="border-b border-black/[0.04]">
                  <td className="py-1.5 pr-3 text-ink-secondary">{row.month}</td>
                  {available.map((series) => (
                    <td key={series.key} className="py-1.5 pr-3 tabular-nums text-ink">
                      {typeof row[series.key] === "number" ? (row[series.key] as number).toFixed(1) : "—"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 4, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid stroke="var(--color-gridline)" vertical={false} />
              <XAxis
                dataKey="month"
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
                domain={[0, 100]}
              />
              <Tooltip content={<ScenarioTooltip />} cursor={{ stroke: "var(--color-axis)", strokeWidth: 1 }} />
              <Legend
                verticalAlign="top"
                height={34}
                iconType="line"
                iconSize={14}
                wrapperStyle={{ fontSize: 11, color: "var(--color-ink-secondary)" }}
              />
              {available.map((series) => (
                <Line
                  key={series.key}
                  type="monotone"
                  dataKey={series.key}
                  name={series.label}
                  stroke={series.color}
                  strokeWidth={series.key === "baseline" ? 2.5 : 2}
                  strokeDasharray={series.key === "baseline" ? undefined : "4 3"}
                  dot={false}
                  activeDot={{ r: 4 }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      <p className="mt-4 text-xs text-ink-muted">
        Risk is measured against <strong>today&apos;s</strong> climatology, so a warmer future reads as
        elevated risk rather than being normalised away — that is what farms and irrigation
        infrastructure are currently adapted to.
      </p>
    </Card>
  );
}
