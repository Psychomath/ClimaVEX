import { AlertTriangle, Banknote, Landmark, Percent, ShieldCheck, TrendingUp } from "lucide-react";
import { StatCard } from "@/components/ui/StatCard";
import { Card, CardHeader } from "@/components/ui/Card";
import { getFinanceReport, getMonteCarloReport } from "@/lib/ml";
import { formatDateTime, formatTry } from "@/lib/format";

export const dynamic = "force-dynamic";

const SCENARIO_LABELS: Record<string, string> = {
  baseline: "Today",
  "ssp2_4_5|2030": "SSP2-4.5 · 2030",
  "ssp2_4_5|2050": "SSP2-4.5 · 2050",
  "ssp5_8_5|2030": "SSP5-8.5 · 2030",
  "ssp5_8_5|2050": "SSP5-8.5 · 2050",
};

const percent = (value: number, digits = 2) => `${(value * 100).toFixed(digits)}%`;

export default async function FinancialPage() {
  const [report, monteCarlo] = await Promise.all([getFinanceReport(), getMonteCarloReport()]);

  if (!report) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-xl font-semibold text-ink">Financial analysis</h1>
        <Card className="flex items-start gap-3">
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[#a56a06]" />
          <div>
            <p className="text-sm font-medium text-ink">No financial report found yet</p>
            <p className="mt-1 text-sm text-ink-secondary">
              Run <code className="rounded bg-page px-1.5 py-0.5 text-xs">python finance_report.py</code>{" "}
              from <code className="rounded bg-page px-1.5 py-0.5 text-xs">ml-service/</code>, then reload.
            </p>
          </div>
        </Card>
      </div>
    );
  }

  const { totals, anchors, assumptions } = report;
  const baseline = monteCarlo?.runs.find((run) => run.scenario === "baseline");
  const worst = monteCarlo?.runs.find((run) => run.scenario === "ssp5_8_5|2050");
  const maxLoss = Math.max(...(monteCarlo?.runs.map((run) => run.var99) ?? [1]));

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-ink">Financial analysis</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Climate risk converted to credit, insurance and subsidy terms — generated{" "}
          {formatDateTime(report.generatedAt)}.
        </p>
      </div>

      <Card className="flex items-start gap-3 border-[#f6d894] bg-[#fdf1d8]">
        <AlertTriangle size={18} className="mt-0.5 shrink-0 text-[#a56a06]" />
        <div>
          <p className="text-sm font-semibold text-[#a56a06]">
            Anchored to published statistics, not fitted to this portfolio
          </p>
          <p className="mt-1 text-sm text-ink-secondary">
            There are no observed defaults, claims or yield losses for these regions. The default-rate{" "}
            <strong>level</strong> comes from a published sector statistic; only its{" "}
            <strong>distribution across regions</strong> comes from the climate index. Every figure here
            is what follows from the stated assumptions below — not a measured property of a real loan
            book, and not sufficient to price or underwrite against.
          </p>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Portfolio exposure"
          value={formatTry(totals.exposureTry)}
          hint={`${totals.loans} loans across ${report.regions.length} regions`}
          icon={<Banknote size={15} />}
        />
        <StatCard
          label="Weighted default rate"
          value={percent(totals.weightedPd)}
          hint={`anchored to ${percent(anchors.baselineAgriculturalPd, 1)} sector NPL`}
          icon={<Percent size={15} />}
        />
        <StatCard
          label="Expected credit loss"
          value={formatTry(totals.expectedCreditLossTry)}
          hint={`PD × LGD ${percent(assumptions.lgd, 0)} × exposure`}
          icon={<TrendingUp size={15} />}
        />
        <StatCard
          label="Insurance premium"
          value={formatTry(totals.commercialPremiumTry)}
          hint={`${percent(totals.portfolioPremiumRate)} of sum insured`}
          icon={<ShieldCheck size={15} />}
        />
      </div>

      <Card>
        <CardHeader
          title="Per-region credit and insurance terms"
          subtitle="Default probability drives credit loss; loss-year frequency drives premium"
        />
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-black/[0.08] text-left text-ink-muted">
                <th className="py-2 pr-3 font-medium">Region</th>
                <th className="py-2 pr-3 text-right font-medium">Exposure</th>
                <th className="py-2 pr-3 text-right font-medium">PD</th>
                <th className="py-2 pr-3 text-right font-medium">Expected loss</th>
                <th className="py-2 pr-3 text-right font-medium">Loss-year rate</th>
                <th className="py-2 pr-3 text-right font-medium">Premium</th>
                <th className="py-2 pr-3 text-right font-medium">State pays</th>
                <th className="py-2 pr-3 text-right font-medium">Farmer pays</th>
              </tr>
            </thead>
            <tbody>
              {report.regions.map((region) => (
                <tr key={region.regionId} className="border-b border-black/[0.04]">
                  <td className="py-2 pr-3 text-ink">{region.name}</td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {formatTry(region.exposureTry)}
                  </td>
                  <td className="py-2 pr-3 text-right font-medium tabular-nums text-ink">
                    {percent(region.defaultProbability)}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {formatTry(region.expectedCreditLossTry)}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {percent(region.lossYearRate, 1)}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {formatTry(region.commercialPremiumTry)}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {formatTry(region.statePaysTry)}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {formatTry(region.farmerPaysTry)}
                  </td>
                </tr>
              ))}
              <tr className="font-semibold">
                <td className="py-2 pr-3 text-ink">Total</td>
                <td className="py-2 pr-3 text-right tabular-nums text-ink">{formatTry(totals.exposureTry)}</td>
                <td className="py-2 pr-3 text-right tabular-nums text-ink">{percent(totals.weightedPd)}</td>
                <td className="py-2 pr-3 text-right tabular-nums text-ink">
                  {formatTry(totals.expectedCreditLossTry)}
                </td>
                <td className="py-2 pr-3" />
                <td className="py-2 pr-3 text-right tabular-nums text-ink">
                  {formatTry(totals.commercialPremiumTry)}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums text-ink">{formatTry(totals.statePaysTry)}</td>
                <td className="py-2 pr-3 text-right tabular-nums text-ink">{formatTry(totals.farmerPaysTry)}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="mt-4 text-xs text-ink-muted">
          Subsidy split follows TARSİM&apos;s scheme — the state pays{" "}
          {percent(anchors.subsidyRate, 0)} of premium for village-based yield insurance, the product
          that covers drought.
        </p>
      </Card>

      {monteCarlo && baseline && (
        <Card>
          <CardHeader
            title="Portfolio loss under climate scenarios"
            subtitle={`${monteCarlo.simulations.toLocaleString()} simulated years per scenario, with regional losses correlated as observed`}
          />
          <div className="flex flex-col gap-2">
            {monteCarlo.runs.map((run) => (
              <div key={run.scenario} className="flex items-center gap-3">
                <span className="w-36 shrink-0 text-xs text-ink-secondary">
                  {SCENARIO_LABELS[run.scenario] ?? run.scenario}
                </span>
                <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-black/[0.06]">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${(run.var99 / maxLoss) * 100}%`,
                      backgroundColor:
                        run.scenario === "baseline" ? "var(--color-series-1)" : "var(--color-series-2)",
                    }}
                  />
                </div>
                <span className="w-28 shrink-0 text-right text-xs tabular-nums text-ink">
                  {formatTry(run.var99)}
                </span>
                <span className="w-16 shrink-0 text-right text-xs tabular-nums text-ink-muted">
                  {run.scenario === "baseline"
                    ? "—"
                    : `${run.var99 / baseline.var99 - 1 >= 0 ? "+" : ""}${((run.var99 / baseline.var99 - 1) * 100).toFixed(0)}%`}
                </span>
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-ink-muted">
            Bars show <strong>VaR99</strong> — the loss exceeded in the worst 1% of years.
            {worst && (
              <>
                {" "}
                Under SSP5-8.5 by 2050 that rises from {formatTry(baseline.var99)} to{" "}
                {formatTry(worst.var99)}.
              </>
            )}
          </p>

          <div className="mt-5 rounded-lg bg-page px-3 py-2.5">
            <p className="text-xs font-semibold text-ink">Correlation is not diversifiable</p>
            <p className="mt-1 text-xs text-ink-secondary">
              Droughts hit whole basins, not single districts. Treating regions as independent puts
              baseline VaR99 at {formatTry(monteCarlo.independentComparison.var99)} instead of{" "}
              {formatTry(baseline.var99)} — understating the tail by{" "}
              <strong>
                {((baseline.var99 / monteCarlo.independentComparison.var99 - 1) * 100).toFixed(0)}%
              </strong>
              . That gap is the reason this is simulated rather than computed in closed form.
            </p>
          </div>
        </Card>
      )}

      <Card>
        <CardHeader
          title="How much of this is the climate model?"
          subtitle="Sensitivity to β, the climate-to-default elasticity — the one parameter that cannot be estimated without real defaults"
        />
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-black/[0.08] text-left text-ink-muted">
                <th className="py-2 pr-3 font-medium">β</th>
                <th className="py-2 pr-3 text-right font-medium">Lowest PD</th>
                <th className="py-2 pr-3 text-right font-medium">Highest PD</th>
                <th className="py-2 pr-3 text-right font-medium">Spread</th>
                <th className="py-2 pr-3 text-right font-medium">Expected loss</th>
              </tr>
            </thead>
            <tbody>
              {report.sensitivity.map((row) => (
                <tr
                  key={row.beta}
                  className={`border-b border-black/[0.04] ${row.beta === assumptions.climateBeta ? "bg-brand-50" : ""}`}
                >
                  <td className="py-2 pr-3 tabular-nums text-ink">
                    {row.beta.toFixed(2)}
                    {row.beta === assumptions.climateBeta && (
                      <span className="ml-2 text-[10px] font-medium text-brand-700">IN USE</span>
                    )}
                    {row.beta === 0 && (
                      <span className="ml-2 text-[10px] font-medium text-ink-muted">NULL MODEL</span>
                    )}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {percent(row.minPd)}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {percent(row.maxPd)}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {row.pdSpreadRatio.toFixed(2)}×
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums text-ink-secondary">
                    {formatTry(row.totalExpectedLoss)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-4 text-xs text-ink-muted">
          At β = 0 the climate index changes nothing and every region carries the sector average — that
          is the null model to compare against. Note that total expected loss is unchanged across every
          row: β redistributes risk between regions, it never invents portfolio-level risk. Only the
          published anchor sets the level.
        </p>
      </Card>

      <Card>
        <CardHeader title="Anchors and assumptions" subtitle="Every number above follows from these" />
        <div className="grid grid-cols-1 gap-x-8 gap-y-3 lg:grid-cols-2">
          <div className="flex flex-col gap-2">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-ink">
              <Landmark size={13} /> Anchored to published figures
            </p>
            {[
              [percent(anchors.baselineAgriculturalPd, 1), anchors.baselinePdSource],
              [percent(anchors.sectorNplCrosscheck, 2), anchors.sectorNplSource],
              [percent(anchors.subsidyRate, 0), anchors.subsidySource],
            ].map(([value, source]) => (
              <div key={source} className="flex gap-2 text-xs">
                <span className="w-12 shrink-0 font-medium tabular-nums text-ink">{value}</span>
                <span className="text-ink-muted">{source}</span>
              </div>
            ))}
          </div>
          <div className="flex flex-col gap-2">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-ink">
              <AlertTriangle size={13} /> Assumed, not measured
            </p>
            {[
              [percent(assumptions.lgd, 0), "Loss given default (Basel foundation-IRB reference)"],
              [assumptions.climateBeta.toFixed(2), "Climate-to-default elasticity β"],
              [percent(assumptions.lossSeverity, 0), "Loss severity given a damaging year"],
              [percent(assumptions.premiumLoading, 0), "Insurer loading over pure premium"],
              [`${assumptions.credibilityConstantYears} yr`, "Credibility constant for premium frequency"],
            ].map(([value, label]) => (
              <div key={label} className="flex gap-2 text-xs">
                <span className="w-12 shrink-0 font-medium tabular-nums text-ink">{value}</span>
                <span className="text-ink-muted">{label}</span>
              </div>
            ))}
          </div>
        </div>
        <ul className="mt-5 flex flex-col gap-1.5 border-t border-black/[0.05] pt-4">
          {[...report.caveats, ...(monteCarlo?.caveats ?? [])].map((caveat) => (
            <li key={caveat} className="flex gap-2 text-xs text-ink-muted">
              <span aria-hidden>·</span>
              <span>{caveat}</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
