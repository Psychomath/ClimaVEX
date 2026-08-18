"""Produces the financial report artifact the dashboard reads: per-region
default probability, expected credit loss, insurance premium, subsidy split,
and the sensitivity analysis behind them.

Written to disk as an artifact rather than computed per request, for the same
reason the training metrics are: the dashboard should render the financial view
with the ML service stopped, and every number on screen should be traceable to a
specific dated run rather than recomputed silently on each page load.

Run: ml-service/.venv/Scripts/python.exe finance_report.py
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

import finance as F  # noqa: E402
from dataset import ARTIFACTS_DIR, build_panel  # noqa: E402
from portfolio import as_arrays, load_portfolio  # noqa: E402
from scenarios import annual_mean_risk  # noqa: E402


def main() -> None:
    panel = build_panel()
    portfolio = load_portfolio(panel)
    arrays = as_arrays(portfolio)
    region_ids = [r.region_id for r in portfolio]

    annual = annual_mean_risk(panel[panel.region_id.isin(region_ids)])
    scores_by_region = [
        annual.loc[annual.region_id == region_id, "peak_risk"].to_numpy() for region_id in region_ids
    ]

    # Same calibration basis as the Monte Carlo, so the report and the
    # simulation can never quote different default probabilities for the same
    # region.
    mapping = F.fit_pd_mapping_over_distribution(scores_by_region, arrays["exposures"])
    mean_risk = np.array([s.mean() for s in scores_by_region])

    # A region's PD is the EXPECTATION of its yearly PD, not the PD of its
    # average year. The logistic is convex here, so those differ -- taking the
    # point estimate reported a portfolio PD of 2.10% against a 2.40% anchor,
    # which looks like a calibration error and is really Jensen's inequality.
    # Averaging over years reconciles this report with both the anchor and the
    # Monte Carlo exactly.
    probabilities = np.array([mapping.apply(s).mean() for s in scores_by_region])
    expected_loss = F.expected_credit_loss(probabilities, arrays["exposures"])

    premiums = F.premium_breakdown(arrays["exposures"], arrays["loss_year_rates"])
    subsidy_budget = float(premiums["statePays"].sum())
    allocation = F.subsidy_allocation(premiums["commercialPremium"], arrays["risk_scores"], subsidy_budget)

    regions = []
    for index, region in enumerate(portfolio):
        regions.append(
            {
                "regionId": region.region_id,
                "name": region.name,
                "exposureTry": region.exposure_try,
                "loansCount": region.loans_count,
                "currentRiskScore": region.risk_score,
                "meanAnnualRisk": float(mean_risk[index]),
                "defaultProbability": float(probabilities[index]),
                "expectedCreditLossTry": float(expected_loss[index]),
                "lossYearRate": region.loss_year_rate,
                "purePremiumRate": float(premiums["pureRate"][index]),
                "commercialPremiumTry": float(premiums["commercialPremium"][index]),
                "statePaysTry": float(premiums["statePays"][index]),
                "farmerPaysTry": float(premiums["farmerPays"][index]),
                "subsidyFlatTry": float(allocation["schemeFaithful"][index]),
                "subsidyRiskTargetedTry": float(allocation["riskTargeted"][index]),
            }
        )

    total_exposure = float(arrays["exposures"].sum())
    report = {
        "generatedAt": pd.Timestamp.now("UTC").isoformat(),
        "totals": {
            "exposureTry": total_exposure,
            "loans": int(arrays["loans"].sum()),
            "weightedPd": float((probabilities * arrays["exposures"]).sum() / total_exposure),
            "expectedCreditLossTry": float(expected_loss.sum()),
            "commercialPremiumTry": float(premiums["commercialPremium"].sum()),
            "statePaysTry": subsidy_budget,
            "farmerPaysTry": float(premiums["farmerPays"].sum()),
            "portfolioPremiumRate": float(premiums["commercialPremium"].sum() / total_exposure),
        },
        "anchors": {
            "baselineAgriculturalPd": F.BASELINE_AGRICULTURAL_PD,
            "baselinePdSource": "TCMB research blog, agriculture-sector NPL ratio 2.4% (June 2016)",
            "sectorNplCrosscheck": F.SECTOR_NPL_CROSSCHECK,
            "sectorNplSource": "BDDK monthly bulletin, all-sector NPL 2.29% (March 2026)",
            "subsidyRate": F.TARSIM_SUBSIDY_DROUGHT_COVER,
            "subsidySource": "TARSİM — state pays 50–70% of premium; 70% for village-based yield insurance",
        },
        "assumptions": {
            "lgd": F.ASSUMPTION_LGD,
            "climateBeta": F.ASSUMPTION_CLIMATE_BETA,
            "lossSeverity": F.ASSUMPTION_LOSS_SEVERITY,
            "premiumLoading": F.ASSUMPTION_PREMIUM_LOADING,
            "credibilityConstantYears": F.CREDIBILITY_CONSTANT_YEARS,
        },
        "sensitivity": F.sensitivity_analysis(scores_by_region, arrays["exposures"]),
        "regions": regions,
        "caveats": [
            "No observed defaults, claims or yield losses exist for this portfolio. The PD LEVEL is "
            "anchored to a published sector NPL ratio; only its DISTRIBUTION across regions comes "
            "from the climate model.",
            "The climate sensitivity of default (beta) cannot be estimated without real defaults. "
            "The sensitivity table shows what the answer would be across a plausible range, "
            "including beta = 0, where the climate index changes nothing.",
            "Loss severity given a damaging year is assumed, not measured, so premium levels scale "
            "directly with it. Only the product of frequency and severity is pinned down.",
            "Premium frequency is measured from a 9-year record and credibility-weighted toward the "
            "portfolio rate; no region has enough history to be priced on its own experience.",
        ],
    }

    path = ARTIFACTS_DIR / "finance-report.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Portfolio: TRY {total_exposure:,.0f} across {len(regions)} regions\n")
    print(f"{'region':34s} {'PD':>7s} {'ECL (TRY)':>12s} {'premium':>12s} {'state':>12s}")
    for row in regions:
        print(
            f"{row['name']:34s} {row['defaultProbability'] * 100:6.2f}% "
            f"{row['expectedCreditLossTry']:12,.0f} {row['commercialPremiumTry']:12,.0f} "
            f"{row['statePaysTry']:12,.0f}"
        )
    totals = report["totals"]
    print(
        f"{'TOTAL':34s} {totals['weightedPd'] * 100:6.2f}% {totals['expectedCreditLossTry']:12,.0f} "
        f"{totals['commercialPremiumTry']:12,.0f} {totals['statePaysTry']:12,.0f}"
    )
    print(f"\nPortfolio premium rate: {totals['portfolioPremiumRate'] * 100:.2f}% of sum insured")
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
