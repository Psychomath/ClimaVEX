"""Monte Carlo simulation of portfolio credit loss under CMIP6 climate
scenarios.

THE QUESTION THIS ANSWERS, and why expected loss alone does not. Expected credit
loss is a single number and it is the easy part -- PD x LGD x EAD, computable on
a napkin. What a lender's capital planning actually needs is the TAIL: how bad
does a bad year get, and how often. That depends almost entirely on whether
regional losses arrive together or independently, and that is a question only a
correlated simulation can answer.

Climate risk is the textbook case of a correlated exposure. A drought does not
strike one district and spare its neighbour; it settles over a basin and hits
every farm in it in the same season. A model treating regions as independent
would diversify that away and report a comfortably thin tail. Measuring the
correlation and simulating it is the entire point of this file. main() runs the
baseline twice, once with the measured correlation and once forcing
independence, so the size of that error is reported rather than argued about.

METHOD. A Gaussian copula:
  1. Take each region's annual MEAN risk score from the observed record.
  2. Measure the rank correlation between regions -- how much they tend to have
     bad years together.
  3. Draw correlated normals, push them through each region's own empirical
     distribution of peak risk. This reproduces the observed marginals exactly
     while imposing the observed dependence, and does not assume any region's
     risk is normally distributed, which it plainly is not.
  4. Map risk to PD with the FROZEN baseline mapping, draw defaults loan by
     loan, and total the losses.

Scenario runs repeat this on the CMIP6-shifted panel, so the marginals move and
the dependence structure is re-measured under that climate.

WHAT THE TAIL NUMBERS ARE WORTH. The correlation is estimated from 9 years. Nine
observations of a 6x6 correlation matrix is very little, which is why it is
shrunk toward the identity before use. Treat VaR99 here as an order of
magnitude, not a capital requirement.
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from scipy.stats import norm

# Portfolio exposure lives in Postgres, so this needs DATABASE_URL before the
# first connection. Loaded at import rather than in main() so the module works
# the same way whether it's run as a script or called by the API.
load_dotenv(Path(__file__).parent.parent / ".env")

import finance as F
from dataset import ARTIFACTS_DIR, build_panel
from portfolio import as_arrays, load_portfolio
from scenarios import (
    SENSITIVITY_FACTORS,
    annual_mean_risk,
    load_deltas,
    project_panel,
)

SIMULATIONS = 50_000
SEED = 42

# With 9 annual observations, an empirical 6x6 correlation matrix is mostly
# noise and can even fail to be positive semi-definite. Shrinking toward the
# identity is the standard remedy; 0.2 keeps the measured structure clearly
# visible while guaranteeing a usable matrix.
CORRELATION_SHRINKAGE = 0.2


@dataclass(frozen=True)
class SimulationResult:
    scenario: str
    losses: np.ndarray
    mean_loss: float
    var95: float
    var99: float
    expected_shortfall99: float
    mean_peak_risk: dict[str, float]

    def summary(self) -> dict:
        return {
            "scenario": self.scenario,
            "meanLoss": self.mean_loss,
            "var95": self.var95,
            "var99": self.var99,
            "expectedShortfall99": self.expected_shortfall99,
            "meanPeakRisk": self.mean_peak_risk,
        }


def correlation_matrix(peaks: pd.DataFrame, region_ids: list[str]) -> np.ndarray:
    """Rank (Spearman) correlation of annual peak risk between regions.

    Rank rather than Pearson because the copula consumes ranks anyway, and
    because rank correlation is far less sensitive to a single extreme year --
    which matters when there are only nine of them.
    """
    wide = peaks.pivot(index="year", columns="region_id", values="peak_risk")
    wide = wide.reindex(columns=region_ids).dropna()
    measured = wide.corr(method="spearman").to_numpy()
    measured = np.nan_to_num(measured, nan=0.0)

    shrunk = (1 - CORRELATION_SHRINKAGE) * measured + CORRELATION_SHRINKAGE * np.eye(len(region_ids))

    # Guarantee positive semi-definiteness: clip any negative eigenvalues that
    # survive shrinkage, then restore unit diagonal.
    eigenvalues, eigenvectors = np.linalg.eigh(shrunk)
    eigenvalues = np.clip(eigenvalues, 1e-6, None)
    repaired = eigenvectors @ np.diag(eigenvalues) @ eigenvectors.T
    scaling = np.sqrt(np.diag(repaired))
    return repaired / np.outer(scaling, scaling)


def simulate(
    peaks: pd.DataFrame,
    region_ids: list[str],
    exposures: np.ndarray,
    loans: np.ndarray,
    mapping: F.PDMapping,
    scenario: str,
    independent: bool = False,
    simulations: int = SIMULATIONS,
    seed: int = SEED,
) -> SimulationResult:
    rng = np.random.default_rng(seed)
    correlation = np.eye(len(region_ids)) if independent else correlation_matrix(peaks, region_ids)

    # Correlated uniforms via the Gaussian copula.
    normals = rng.multivariate_normal(np.zeros(len(region_ids)), correlation, size=simulations)
    uniforms = norm.cdf(normals)

    # Push through each region's own empirical distribution of annual peak risk.
    simulated_risk = np.empty_like(uniforms)
    for index, region_id in enumerate(region_ids):
        observed = peaks.loc[peaks.region_id == region_id, "peak_risk"].to_numpy()
        simulated_risk[:, index] = np.quantile(observed, uniforms[:, index])

    probabilities = mapping.apply(simulated_risk)

    # Defaults drawn loan by loan, so within-region idiosyncratic risk still
    # diversifies -- only the climate driver is shared.
    loan_counts = np.maximum(loans.astype(int), 1)
    exposure_per_loan = exposures / loan_counts
    defaults = rng.binomial(loan_counts[None, :], probabilities)
    losses = (defaults * exposure_per_loan[None, :] * F.ASSUMPTION_LGD).sum(axis=1)

    tail = losses[losses >= np.quantile(losses, 0.99)]
    return SimulationResult(
        scenario=scenario,
        losses=losses,
        mean_loss=float(losses.mean()),
        var95=float(np.quantile(losses, 0.95)),
        var99=float(np.quantile(losses, 0.99)),
        expected_shortfall99=float(tail.mean()) if len(tail) else float(losses.max()),
        mean_peak_risk={
            region_id: float(peaks.loc[peaks.region_id == region_id, "peak_risk"].mean())
            for region_id in region_ids
        },
    )


def main() -> None:
    panel = build_panel()
    portfolio = load_portfolio(panel)
    region_ids = [r.region_id for r in portfolio]
    arrays = as_arrays(portfolio)

    product_panel = panel[panel.region_id.isin(region_ids)]
    baseline_peaks = annual_mean_risk(product_panel)

    # Calibrate over the distribution of ANNUAL MEAN scores -- the same quantity,
    # on the same scale, that the simulation will feed back in. See
    # fit_pd_mapping_over_distribution for the two ways this goes wrong quietly,
    # and annual_mean_risk for why the mean rather than the peak drives credit.
    scores_by_region = [
        baseline_peaks.loc[baseline_peaks.region_id == region_id, "peak_risk"].to_numpy()
        for region_id in region_ids
    ]
    mapping = F.fit_pd_mapping_over_distribution(scores_by_region, arrays["exposures"])

    print(f"{len(portfolio)} regions, TRY {arrays['exposures'].sum():,.0f} exposure, "
          f"{int(arrays['loans'].sum())} loans")
    print(f"{SIMULATIONS:,} simulated years per scenario\n")

    runs = [
        simulate(baseline_peaks, region_ids, arrays["exposures"], arrays["loans"], mapping, "baseline")
    ]

    deltas = load_deltas()
    for scenario in deltas["scenarios"]:
        for horizon in deltas["horizons"]:
            projected = project_panel(product_panel, deltas, scenario, horizon)
            runs.append(
                simulate(
                    annual_mean_risk(projected),
                    region_ids,
                    arrays["exposures"],
                    arrays["loans"],
                    mapping,
                    f"{scenario}|{horizon}",
                )
            )

    print(f"{'scenario':22s} {'mean loss':>14s} {'VaR95':>14s} {'VaR99':>14s} {'ES99':>14s}")
    for run in runs:
        print(
            f"{run.scenario:22s} {run.mean_loss:14,.0f} {run.var95:14,.0f} "
            f"{run.var99:14,.0f} {run.expected_shortfall99:14,.0f}"
        )

    baseline = runs[0]
    print(f"\nChange vs baseline:")
    for run in runs[1:]:
        print(
            f"  {run.scenario:22s} mean {run.mean_loss / baseline.mean_loss - 1:+6.1%}   "
            f"VaR99 {run.var99 / baseline.var99 - 1:+6.1%}"
        )

    # --- How much does the un-measurable variance change actually matter? ----
    # Phase 5 shipped "delta-change shifts the mean only, so tails understate"
    # as a bare caveat. experiments/variance_change.py then established that the
    # real variance change cannot be estimated from a single model run with ten
    # years a window -- so the caveat cannot be closed by measuring harder.
    #
    # What CAN be done is bound it: sweep the assumed inflation and report the
    # elasticity. That converts "this number understates by an unknown amount"
    # into "this number moves X% per 10% of extra variability", which is the
    # form a lender can actually use.
    print("\nSensitivity of the tail to assumed variability change")
    print("(the factor is an assumption -- see scenarios.ASSUMPTION_VARIANCE_INFLATION)")
    no_deltas = {"deltas": {}}
    sensitivity: list[dict] = []
    for label, source_deltas, scenario_key, horizon_key in (
        ("baseline", no_deltas, "baseline", "n/a"),
        ("ssp5_8_5|2050", deltas, "ssp5_8_5", "2050"),
    ):
        reference_var99 = None
        for factor in SENSITIVITY_FACTORS:
            stressed = project_panel(
                product_panel, source_deltas, scenario_key, horizon_key, variance_inflation=factor
            )
            run = simulate(
                annual_mean_risk(stressed), region_ids, arrays["exposures"], arrays["loans"],
                mapping, f"{label}@var{factor:.2f}",
            )
            if reference_var99 is None:
                reference_var99 = run.var99
            change = run.var99 / reference_var99 - 1
            sensitivity.append(
                {
                    "scenario": label,
                    "varianceInflation": factor,
                    "meanLossTry": run.mean_loss,
                    "var99Try": run.var99,
                    "var99ChangeVsNoInflation": change,
                }
            )
            print(
                f"  {label:16s} x{factor:.2f}   VaR99 {run.var99:14,.0f}   "
                f"{change:+7.1%} vs no inflation"
            )

    # The correlation question, answered rather than asserted.
    independent = simulate(
        baseline_peaks, region_ids, arrays["exposures"], arrays["loans"], mapping,
        "baseline-independent", independent=True,
    )
    print("\nDoes regional correlation matter?")
    print(f"  correlated   VaR99 {baseline.var99:14,.0f}")
    print(f"  independent  VaR99 {independent.var99:14,.0f}")
    print(f"  understatement if correlation is ignored: {baseline.var99 / independent.var99 - 1:+.1%}")

    output = {
        "generatedAt": pd.Timestamp.now("UTC").isoformat(),
        "simulations": SIMULATIONS,
        "totalExposureTry": float(arrays["exposures"].sum()),
        "assumptions": {
            "baselinePd": F.BASELINE_AGRICULTURAL_PD,
            "lgd": F.ASSUMPTION_LGD,
            "climateBeta": F.ASSUMPTION_CLIMATE_BETA,
            "correlationShrinkage": CORRELATION_SHRINKAGE,
        },
        "runs": [run.summary() for run in runs],
        "independentComparison": independent.summary(),
        "caveats": [
            "Correlation is estimated from 9 annual observations and shrunk toward the identity; "
            "VaR99 is an order of magnitude, not a capital requirement.",
            "No observed default data exists for this portfolio — the PD level is anchored to a "
            "published sector NPL ratio and only its distribution across regions is modelled.",
            "Delta-change scenarios shift the climate mean only. The change in VARIABILITY is not "
            "represented because it is not estimable from a single model run with ten-year "
            "windows (experiments/variance_change.py). Its size is bounded instead: VaR99 moves "
            "about +4% for every 10% of assumed extra interannual variability "
            "(experiments/variance_sensitivity.py).",
            "Emissions pathways barely diverge before ~2040, and the 4-model ensemble now measures that rather than asserting it: at 2030 SSP5-8.5 exceeds SSP2-4.5 in all six regions (correct ordering, unlike the earlier single model), but by ~0.05 C against an across-model spread of ~0.6 C, so the two pathways are NOT separable at 2030. The 2050 gap is comparable to the spread and is the one that reflects the scenarios themselves.",
        ],
    }
    path = ARTIFACTS_DIR / "monte-carlo.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"\nWrote {path}")


if __name__ == "__main__":
    main()
