"""Bounds how much the un-measurable change in climate VARIABILITY moves the
portfolio tail.

WHY THIS IS AN EXPERIMENT AND NOT A RESULT. Phase 5 shipped the caveat "delta-
change shifts the mean only, so tail numbers understate" with no number attached
to it. experiments/variance_change.py then established that the real variance
change cannot be recovered from what is on disk: ten years per window puts the
sampling standard deviation of log(sigma_future/sigma_historical) at 1/3, and
against that floor 1 of 24 temperature cases and 0 of 24 precipitation cases
reached two standard errors from "no change". So the caveat cannot be closed by
measuring harder with this data.

What is still possible, and is what this does, is to bound it. Sweep the assumed
variance inflation and report how far VaR99 travels. That turns "understates by
an unknown amount" into "understates by roughly X% for every 10% of extra
variability" -- a number a lender can hold against a capital buffer, and a
direct answer to how urgently the multi-model ensemble is needed.

The factor itself remains an assumption. Nothing here estimates it.

EXPOSURE PROVENANCE, STATED BECAUSE IT MATTERS. simulate.py reads exposure from
Postgres. This script instead reads it from the committed artifacts/finance-
report.json, which was generated from that database, so the sweep can run with
the database down. That makes it reproducible offline but frozen: if exposure
changes in Postgres, this script keeps reporting the old portfolio until the
report is regenerated. The RATIOS it reports -- which is the entire output --
are far less sensitive to that than absolute lira figures would be.

The same sweep is wired into simulate.py's main() against the live database;
this exists so the number can be produced without one.

Run: ml-service/.venv/Scripts/python.exe experiments/variance_sensitivity.py
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import finance as F  # noqa: E402
from dataset import ARTIFACTS_DIR, build_panel  # noqa: E402
from portfolio import as_arrays  # noqa: E402
from scenarios import SENSITIVITY_FACTORS, annual_mean_risk, load_deltas, project_panel  # noqa: E402
from simulate import simulate  # noqa: E402

FINANCE_REPORT = ARTIFACTS_DIR / "finance-report.json"


def portfolio_from_report(panel) -> list[F.RegionExposure]:
    """Rebuilds the portfolio from the committed finance report instead of the
    database. Risk score and loss-year rate are recomputed from the panel rather
    than read back, so only the two genuinely external fields -- exposure and
    loan count -- come from the frozen file.
    """
    if not FINANCE_REPORT.exists():
        raise FileNotFoundError(
            f"{FINANCE_REPORT} not found -- run `python finance_report.py` with the database up."
        )
    report = json.loads(FINANCE_REPORT.read_text(encoding="utf-8"))

    from portfolio import loss_year_rates

    rates = loss_year_rates(panel)
    latest = panel.sort_values("date").groupby("region_id").tail(1).set_index("region_id")

    portfolio = []
    for row in report["regions"]:
        region_id = row["regionId"]
        if region_id not in latest.index:
            continue
        portfolio.append(
            F.RegionExposure(
                region_id=region_id,
                name=row["name"],
                exposure_try=float(row["exposureTry"]),
                loans_count=int(row["loansCount"]),
                risk_score=float(latest.loc[region_id, "risk_score"]),
                loss_year_rate=float(rates.get(region_id, 0.0)),
            )
        )
    return portfolio


def main() -> None:
    panel = build_panel()
    portfolio = portfolio_from_report(panel)
    region_ids = [r.region_id for r in portfolio]
    arrays = as_arrays(portfolio)

    product_panel = panel[panel.region_id.isin(region_ids)]
    baseline_peaks = annual_mean_risk(product_panel)
    scores_by_region = [
        baseline_peaks.loc[baseline_peaks.region_id == region_id, "peak_risk"].to_numpy()
        for region_id in region_ids
    ]
    mapping = F.fit_pd_mapping_over_distribution(scores_by_region, arrays["exposures"])

    print(f"{len(portfolio)} regions, TRY {arrays['exposures'].sum():,.0f} exposure "
          f"(exposure from {FINANCE_REPORT.name})")
    print("Sweeping the ASSUMED change in interannual variability.\n")

    deltas = load_deltas()
    no_deltas = {"deltas": {}}

    cases = [("baseline", no_deltas, "baseline", "n/a")]
    for scenario in deltas["scenarios"]:
        for horizon in deltas["horizons"]:
            cases.append((f"{scenario}|{horizon}", deltas, scenario, horizon))

    print(f"{'scenario':22s} {'factor':>7s} {'mean loss':>14s} {'VaR99':>14s} {'vs x1.00':>10s}")
    results: list[dict] = []
    elasticities: list[float] = []

    for label, source, scenario_key, horizon_key in cases:
        reference = None
        for factor in SENSITIVITY_FACTORS:
            stressed = project_panel(
                product_panel, source, scenario_key, horizon_key, variance_inflation=factor
            )
            run = simulate(
                annual_mean_risk(stressed), region_ids, arrays["exposures"], arrays["loans"],
                mapping, f"{label}@{factor:.2f}",
            )
            if reference is None:
                reference = run.var99
            change = run.var99 / reference - 1
            results.append(
                {
                    "scenario": label,
                    "varianceInflation": factor,
                    "meanLossTry": run.mean_loss,
                    "var99Try": run.var99,
                    "var99ChangeVsNoInflation": change,
                }
            )
            print(
                f"{label:22s} {factor:>7.2f} {run.mean_loss:14,.0f} {run.var99:14,.0f} {change:>+10.1%}"
            )
            if factor != 1.0:
                elasticities.append(change / (factor - 1.0))
        print()

    print("=" * 74)
    print("VERDICT")
    print("=" * 74)
    mean_elasticity = float(np.mean(elasticities))
    print(f"  VaR99 moves about {mean_elasticity * 0.1:+.1%} for every 10% of assumed")
    print(f"  extra interannual variability (elasticity {mean_elasticity:+.2f}).")
    print()
    print("  Phase 5 reported tail numbers on the assumption of unchanged variability.")
    print("  This is the size of that assumption, not a correction to those numbers --")
    print("  the true factor is unknown and this data cannot recover it.")

    output = {
        "generatedAt": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "purpose": "Bounds the effect of the unmeasurable change in climate variability on the tail.",
        "exposureSource": FINANCE_REPORT.name,
        "factorsSwept": SENSITIVITY_FACTORS,
        "var99ElasticityToVariance": mean_elasticity,
        "results": results,
        "caveats": [
            "The variance-inflation factor is an ASSUMPTION swept across a range, not an "
            "estimate. experiments/variance_change.py shows it is not recoverable from a "
            "single model run with ten-year windows.",
            "Exposure is read from the committed finance report rather than the live database, "
            "so absolute lira figures are frozen at that report's date; the reported ratios are "
            "the intended output.",
        ],
    }
    path = ARTIFACTS_DIR / "variance-sensitivity.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"\nWrote {path}")


if __name__ == "__main__":
    main()
