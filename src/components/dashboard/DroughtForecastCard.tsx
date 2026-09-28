import { ArrowDownRight, ArrowRight, ArrowUpRight, Brain } from "lucide-react";
import { Card, CardHeader } from "@/components/ui/Card";
import type { RegionForecast } from "@/lib/types";

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

const DIRECTION = {
  drying: { icon: ArrowDownRight, color: "#b8461f", label: "Drying" },
  wetting: { icon: ArrowUpRight, color: "#0ca30c", label: "Wetting" },
  stable: { icon: ArrowRight, color: "#a56a06", label: "Stable" },
} as const;

/** Turns a raw feature name from the model into something a credit officer can
 * read. The model's own names (z_rain__t_minus_1) are precise and unreadable;
 * the mapping is kept here rather than in Python so the API keeps returning
 * exactly the identifiers the model was trained on. */
function describeFeature(feature: string): string {
  const [base, lag] = feature.split("__");
  const monthsAgo = lag?.replace("t_minus_", "");
  const names: Record<string, string> = {
    z_rain: "Rainfall vs normal",
    z_soil: "Soil moisture vs normal",
    z_temp: "Temperature vs normal",
    rainfall_mm: "Rainfall",
    temperature_c: "Temperature",
    soil_moisture_pct: "Soil moisture",
    structural_exposure: "Standing climatic exposure",
    rain_3mo_total_mm: "Rainfall, last 3 months",
    rain_6mo_total_mm: "Rainfall, last 6 months",
    growing_degree_months: "Accumulated growing heat",
    soil_3mo_mean_pct: "Soil moisture, 3-month average",
    soil_6mo_mean_pct: "Soil moisture, 6-month average",
    z_sw1: "Topsoil moisture vs normal",
    z_sw2: "Root-zone moisture vs normal",
    swvl1: "Topsoil moisture (0–7 cm)",
    swvl2: "Root-zone moisture (7–28 cm)",
    root_soil_3mo_mean_m3m3: "Root-zone moisture, 3-month average",
    root_soil_6mo_mean_m3m3: "Root-zone moisture, 6-month average",
    target_month_sin: "Season",
    target_month_cos: "Season",
  };
  const label = names[base] ?? base;
  return monthsAgo ? `${label} (${monthsAgo} month${monthsAgo === "1" ? "" : "s"} ago)` : label;
}

export function DroughtForecastCard({ forecast }: { forecast: RegionForecast }) {
  const direction = DIRECTION[forecast.direction];
  const DirectionIcon = direction.icon;
  const targetMonth = `${MONTHS[forecast.targetMonth - 1]} ${forecast.targetYear}`;
  const maxContribution = Math.max(...forecast.topContributions.map((c) => Math.abs(c.contribution)), 0.001);

  return (
    <Card>
      <CardHeader
        title="Drought forecast"
        subtitle={`Root-zone soil-moisture anomaly predicted for ${targetMonth}, from the 6 months up to ${MONTHS[forecast.lastObservedMonth - 1]} ${forecast.lastObservedYear}`}
      />

      <div className="flex flex-wrap items-center gap-x-8 gap-y-4">
        <div>
          <p className="text-[10px] font-medium uppercase text-ink-muted">Forecast anomaly</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums" style={{ color: direction.color }}>
            {forecast.predictedSoilAnomaly >= 0 ? "+" : ""}
            {forecast.predictedSoilAnomaly.toFixed(2)} σ
          </p>
        </div>
        <div>
          <p className="text-[10px] font-medium uppercase text-ink-muted">Current</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-ink-secondary">
            {forecast.currentSoilAnomaly >= 0 ? "+" : ""}
            {forecast.currentSoilAnomaly.toFixed(2)} σ
          </p>
        </div>
        <div className="flex items-center gap-1.5 rounded-full px-3 py-1" style={{ backgroundColor: `${direction.color}18` }}>
          <DirectionIcon size={15} style={{ color: direction.color }} />
          <span className="text-xs font-semibold" style={{ color: direction.color }}>
            {direction.label}
          </span>
        </div>
      </div>

      <p className="mt-4 text-sm text-ink-secondary">{forecast.interpretation}</p>

      <div className="mt-5">
        <p className="text-xs font-semibold text-ink">What drove this forecast</p>
        <p className="mt-0.5 text-xs text-ink-muted">
          Exact TreeSHAP contributions. Bars left of centre push the forecast drier, right push it wetter;
          together with the model&apos;s baseline of {forecast.baseValue.toFixed(2)} σ they sum exactly to
          the prediction.
        </p>
        <div className="mt-3 flex flex-col gap-2">
          {forecast.topContributions.map((contribution) => {
            const width = (Math.abs(contribution.contribution) / maxContribution) * 50;
            const isNegative = contribution.contribution < 0;
            return (
              <div key={contribution.feature} className="flex items-center gap-3">
                <span
                  className="w-52 shrink-0 truncate text-xs text-ink-secondary"
                  title={contribution.feature}
                >
                  {describeFeature(contribution.feature)}
                </span>
                <div className="relative h-2 flex-1 rounded-full bg-black/[0.06]">
                  <div className="absolute inset-y-0 left-1/2 w-px bg-black/[0.15]" />
                  <div
                    className="absolute inset-y-0 rounded-full"
                    style={{
                      width: `${width}%`,
                      [isNegative ? "right" : "left"]: "50%",
                      backgroundColor: isNegative ? "#b8461f" : "#0ca30c",
                    }}
                  />
                </div>
                <span className="w-16 shrink-0 text-right text-xs tabular-nums text-ink-muted">
                  {contribution.contribution >= 0 ? "+" : ""}
                  {contribution.contribution.toFixed(3)}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div className="mt-5 flex items-start gap-2 rounded-lg bg-page px-3 py-2.5">
        <Brain size={15} className="mt-0.5 shrink-0 text-ink-muted" />
        <p className="text-xs text-ink-secondary">
          This is a <strong>prediction</strong>, unlike the risk score above, which is computed directly
          from measurements. On held-out months it explains{" "}
          <strong className="tabular-nums">
            {forecast.modelSkill.r2VsPersistence !== null
              ? `${(forecast.modelSkill.r2VsPersistence * 100).toFixed(0)}%`
              : "—"}
          </strong>{" "}
          of the error left by assuming this month&apos;s conditions simply continue, with a typical error
          of{" "}
          <strong className="tabular-nums">
            {forecast.modelSkill.maeSigma !== null ? forecast.modelSkill.maeSigma.toFixed(2) : "—"} σ
          </strong>
          . Useful as an early warning; not precise enough to underwrite against on its own.
        </p>
      </div>
    </Card>
  );
}
