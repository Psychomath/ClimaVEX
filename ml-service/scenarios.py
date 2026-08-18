"""Applies CMIP6 climate deltas to the observed record and re-scores it, giving
the risk index each region would carry under 2030 and 2050 conditions.

The method, and why it is shaped this way:

  Delta-change (build_projections.py) gives a per-region, per-calendar-month
  shift in temperature and a multiplier on rainfall. Rather than trying to
  invent future weather, this module takes the ACTUAL observed months of
  2018-2026 and asks what each of them would have scored had it occurred under
  the shifted climate. Real observed variability is preserved exactly -- the
  sequence of wet and dry months, their persistence, and crucially the
  correlation between regions -- and only the climate baseline moves.

  Anomalies are then re-measured against the UNSHIFTED historical climatology.
  That is the whole point: risk is defined relative to what farms, crop
  varieties and irrigation infrastructure are currently adapted to. A future
  where every August is 3 C hotter should read as elevated risk, not normalize
  away into "that is simply what August is now".

TWO LIMITS THAT MATTER, both consequences of delta-change:

  - Only the MEAN shifts by default. Real climate change also widens variance
    and changes the shape of extremes. That change is NOT estimable from the
    data on hand -- ten years per window puts the sampling noise on a variance
    ratio far above any signal, measured in experiments/variance_change.py --
    so it is left as the explicit ASSUMPTION_VARIANCE_INFLATION knob rather
    than fitted. Its consequence is bounded instead of hand-waved: VaR99 moves
    roughly +4% per 10% of assumed extra variability
    (experiments/variance_sensitivity.py).
  - Vegetation is not projected. CMIP6 supplies temperature and precipitation,
    not NDVI, and Phase 4 measured that weather does not predict NDVI anomalies
    here anyway (R^2 -0.05 vs climatology). z_ndvi is therefore held at its
    observed value, which understates drought slightly, since a hotter drier
    climate would depress vegetation further.

  Soil moisture IS projected, because it carries most of the drought signal and
  holding it fixed would neuter the entire exercise. It is transferred through
  a first-order empirical response fitted on the panel -- see SOIL_RESPONSE.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from dataset import ARTIFACTS_DIR, add_hazards, build_panel, climatology_stats

PROJECTIONS_PATH = ARTIFACTS_DIR / "projections" / "cmip6_deltas.json"

# Fitted on the 1789-month panel (experiments/fit_soil_response.py):
# z_soil ~ b_rain*z_rain + b_temp*z_temp, R^2 = 0.48. Signs are the physical
# expectation -- rain wets the soil, heat dries it -- and the magnitudes say
# soil-moisture anomalies track precipitation anomalies far more strongly than
# temperature, which is what a soil-water balance would predict.
#
# Refit 2026-08-19 with real per-region soil normalization live for 13/18 regions
# (ingest/soil_properties.py): {0.478, -0.073, R^2 0.271}. R^2 dropped a lot from
# the previous refit's 0.480 -- expected, not a regression. With one flat
# wilting-point/field-capacity constant shared by every region, every region's
# soil moisture responded to a given rain/temp anomaly identically BY
# CONSTRUCTION. With real per-region texture, soil-moisture sensitivity to
# rain/temp genuinely differs by region (a sandy soil's narrower field-
# capacity/wilting-point band means the same rain event produces a sharper
# z_soil swing than in clay), so one pooled (b_rain, b_temp) across all 18
# regions now explains less of a genuinely more heterogeneous relationship.
# A per-region fit would recover more of it; not done here since SOIL_RESPONSE
# is used as a single global constant throughout this module and splitting it
# by region is a larger change than a refit. Re-run
# experiments/fit_soil_response.py after any future panel or soil-profile
# rebuild rather than assume these still apply.
#
# This is a first-order empirical transfer, NOT a land-surface model. It carries
# no soil type, no rooting depth, no irrigation, and no memory of last month's
# moisture. It is used only to move soil moisture in response to a projected
# climate shift; observed soil moisture is never touched by it.
SOIL_RESPONSE = {"z_rain": 0.478, "z_temp": -0.073, "r_squared": 0.271}


def load_deltas() -> dict:
    if not PROJECTIONS_PATH.exists():
        raise FileNotFoundError(
            f"{PROJECTIONS_PATH} not found — run `python build_projections.py` first."
        )
    return json.loads(PROJECTIONS_PATH.read_text(encoding="utf-8"))


# How much wider (or narrower) year-to-year variability is assumed to become,
# as a multiplier on each month's anomaly about its own climatology. 1.0 means
# "shape unchanged, mean shifts only" -- exactly what plain delta-change does,
# so the default reproduces the Phase 5 numbers bit for bit.
#
# This is an ASSUMPTION, not a measurement, and it is deliberately not fitted.
# experiments/variance_change.py tried to estimate it from the cached CMIP6
# output and found it is not estimable here: each calendar month has ten values
# per window, which puts the standard deviation of log(sigma_future/sigma_hist)
# at 1/3 from sampling alone. Against that floor, 1 of 24 temperature cases and
# 0 of 24 precipitation cases reached two standard errors from "no change", and
# the month-to-month spread of the ratios (0.339 and 0.341) sat essentially ON
# the 0.333 noise floor -- i.e. the per-month pattern is sampling noise with no
# resolvable structure underneath. Fitting a ratio to that would inject noise
# into the scenarios and label it climate.
#
# Leaving it at 1.0 is therefore the honest default, but "we cannot measure it"
# is not the same as "it does not matter". SENSITIVITY_FACTORS below bounds how
# much it matters, which is the part a lender actually needs.
ASSUMPTION_VARIANCE_INFLATION = 1.0

# Swept by simulate.py to turn the unquantified "tail numbers understate"
# caveat into a measured elasticity. The range is illustrative, not projected:
# the IPCC AR6 direction of travel for this region is wider variability, so the
# upper end is where the interest is.
SENSITIVITY_FACTORS = [1.0, 1.1, 1.2, 1.3]


def project_panel(
    panel: pd.DataFrame,
    deltas: dict,
    scenario: str,
    horizon: str,
    variance_inflation: float = ASSUMPTION_VARIANCE_INFLATION,
) -> pd.DataFrame:
    """Re-scores every observed region-month under the given scenario/horizon.

    Returns a panel of the same shape with shifted climate variables, shifted
    anomalies, and recomputed hazards and risk scores. Regions with no CMIP6
    deltas are returned unchanged rather than dropped, so the portfolio stays
    whole and a missing projection is visible as "no change" rather than as a
    missing region.

    `variance_inflation` widens each month's departure from its own climatology
    before the mean shift is applied, so the projected series can carry a change
    in VARIABILITY and not only a change in level. At the default of 1.0 this is
    an exact no-op -- see ASSUMPTION_VARIANCE_INFLATION for why that is the
    default and why it is not fitted.
    """
    stats = climatology_stats().set_index(["region_id", "month"])
    projected = panel.copy()

    temperature_shift = np.zeros(len(projected))
    rainfall_multiplier = np.ones(len(projected))

    region_deltas = deltas["deltas"]
    for position, row in enumerate(projected.itertuples()):
        horizons = region_deltas.get(row.region_id, {}).get(scenario, {})
        values = horizons.get(horizon)
        if not values:
            continue
        month = str(row.month)
        temperature_shift[position] = values["temperatureDeltaC"].get(month, 0.0)
        rainfall_multiplier[position] = values["rainfallRatio"].get(month, 1.0)

    # Climatological means are needed BEFORE the shift, because variance
    # inflation is defined about the present-day climatology -- the level a
    # month is anomalous *relative to*.
    keys = list(zip(projected["region_id"], projected["month"]))
    sigma_temp = stats.loc[keys, "sigma_temp"].to_numpy()
    sigma_rain = stats.loc[keys, "sigma_rain"].to_numpy()
    mean_temp = stats.loc[keys, "mean_temp"].to_numpy()
    mean_rain = stats.loc[keys, "mean_rain"].to_numpy()

    if variance_inflation != 1.0:
        # Stretch each observation away from its climatological mean, leaving
        # that mean untouched, so this changes spread without changing level.
        projected["temperature_c"] = mean_temp + (
            projected["temperature_c"].to_numpy() - mean_temp
        ) * variance_inflation
        # Rainfall is floored at zero: stretching a dry month downward must not
        # produce negative rain, which the multiplicative delta alone could
        # never do but an anomaly stretch can.
        projected["rainfall_mm"] = np.maximum(
            mean_rain + (projected["rainfall_mm"].to_numpy() - mean_rain) * variance_inflation,
            0.0,
        )

    projected["temperature_c"] = projected["temperature_c"] + temperature_shift
    projected["rainfall_mm"] = projected["rainfall_mm"] * rainfall_multiplier

    # Re-standardize against the UNSHIFTED baseline climatology.

    z_temp_before = projected["z_temp"].to_numpy()
    z_rain_before = projected["z_rain"].to_numpy()

    projected["z_temp"] = (projected["temperature_c"].to_numpy() - mean_temp) / sigma_temp
    projected["z_rain"] = (projected["rainfall_mm"].to_numpy() - mean_rain) / sigma_rain

    # Soil moisture follows the shift in rainfall and temperature.
    projected["z_soil"] = (
        projected["z_soil"].to_numpy()
        + SOIL_RESPONSE["z_rain"] * (projected["z_rain"].to_numpy() - z_rain_before)
        + SOIL_RESPONSE["z_temp"] * (projected["z_temp"].to_numpy() - z_temp_before)
    )
    # Keep the reported percentage consistent with the shifted anomaly, so the
    # dashboard and the index can never disagree about how wet the soil is.
    sigma_soil = stats.loc[keys, "sigma_soil"].to_numpy()
    mean_soil = stats.loc[keys, "mean_soil"].to_numpy()
    projected["soil_moisture_pct"] = np.clip(projected["z_soil"] * sigma_soil + mean_soil, 0, 100)

    # structural_exposure is CARRIED OVER, not recomputed. It used to be dropped
    # and rebuilt here, on the stated grounds that "the climatology has moved" --
    # but it has not: this function shifts observations (temperature_c,
    # rainfall_mm and the anomalies derived from them) and never touches the
    # climatology_* columns that add_structural_exposure actually reads. So the
    # recompute could not reflect any shift, and it did real damage instead.
    #
    # add_structural_exposure percentile-ranks across whatever panel it is given.
    # Callers pass the 6 product regions, so rebuilding here re-ranked those 6
    # against each other, while the baseline panel carried the 18-region ranking
    # build_panel had produced. Scenario and baseline were then being compared on
    # two different scales. Measured: a ZERO-delta projection, which must by
    # definition change nothing, moved mean risk from 50.58 to 48.63 and mean
    # structural exposure from 55.21 to 50.34 -- so part of every Phase 5
    # scenario-vs-baseline change was this artefact rather than climate.
    #
    # Keeping the present-day ranking is also the consistent choice: anomalies
    # here are deliberately measured against the unshifted climatology, because
    # risk is relative to what farms are currently adapted to. Structural
    # exposure follows the same rule.
    return add_hazards(projected)


def annual_peak_risk(panel: pd.DataFrame) -> pd.DataFrame:
    """Highest risk score each region reached in each year."""
    return panel.groupby(["region_id", "year"])["risk_score"].max().reset_index(name="peak_risk")


def annual_mean_risk(panel: pd.DataFrame) -> pd.DataFrame:
    """Mean risk score across each region-year — the driver for credit risk.

    Annual PEAK was tried first and is the wrong choice here, for a measurable
    reason: every one of these regions reaches roughly 80 in some summer month,
    so peak risk spans just 3.4 points across the whole portfolio (standard
    deviation 1.19). It saturates, and a saturated driver cannot tell a
    chronically stressed region from a mildly stressed one -- feeding it through
    the PD mapping collapsed default probabilities into a 1.92-2.25% band and
    threw away the discrimination the climate index actually has.

    The annual mean spans 6.0 points (standard deviation 2.50) and keeps real
    year-to-year variability (6.4 within-region). It is also the better story:
    a farm's ability to service debt responds to the season-long burden of
    stress, not to whether one August was extreme.

    Peak is still the right notion for INSURANCE, where a single catastrophic
    month triggers a payout -- which is why the premium path keys off level-5
    months instead. Different financial products, different triggers.
    """
    return panel.groupby(["region_id", "year"])["risk_score"].mean().reset_index(name="peak_risk")


def scenario_summary(region_ids: list[str] | None = None) -> dict:
    """Baseline plus every scenario/horizon combination, as mean annual peak
    risk per region — the input the Monte Carlo shifts its marginals by."""
    deltas = load_deltas()
    panel = build_panel()
    if region_ids:
        panel = panel[panel.region_id.isin(region_ids)]

    baseline = annual_peak_risk(panel).groupby("region_id")["peak_risk"].mean()
    summary = {"baseline": {region: round(float(value), 2) for region, value in baseline.items()}}

    for scenario in deltas["scenarios"]:
        for horizon in deltas["horizons"]:
            projected = project_panel(panel, deltas, scenario, horizon)
            peaks = annual_peak_risk(projected).groupby("region_id")["peak_risk"].mean()
            summary[f"{scenario}|{horizon}"] = {
                region: round(float(value), 2) for region, value in peaks.items()
            }

    return {
        "model": deltas["model"],
        "method": deltas["method"],
        "baselinePeriod": deltas["baselinePeriod"],
        "horizons": deltas["horizons"],
        "caveats": deltas["caveats"]
        + [
            "Anomalies are re-measured against the present-day climatology, so a warmer "
            "baseline reads as elevated risk rather than being normalized away.",
            "Vegetation (NDVI) is not projected; CMIP6 supplies no vegetation variable and "
            "weather was measured not to predict NDVI anomalies in this dataset.",
            f"Soil moisture is projected through a first-order empirical response "
            f"(R^2 {SOIL_RESPONSE['r_squared']:.2f}), not a land-surface model.",
            "Emissions pathways barely diverge before ~2040, and the 4-model ensemble now measures that rather than asserting it: at 2030 SSP5-8.5 exceeds SSP2-4.5 in all six regions (correct ordering, unlike the earlier single model), but by ~0.05 C against an across-model spread of ~0.6 C, so the two pathways are NOT separable at 2030. The 2050 gap is comparable to the spread and is the one that reflects the scenarios themselves.",
        ],
        "meanAnnualPeakRisk": summary,
    }


def monthly_profiles(region_ids: list[str]) -> dict:
    """Mean risk score by calendar month, per region, for every scenario.

    Twelve points per series, which is what the dashboard's scenario chart
    plots. Averaging over the years within each window is deliberate: a single
    projected year is weather, and the chart is meant to show the seasonal
    SHAPE of risk under each pathway -- where in the year the stress lands, and
    how much the pathways diverge -- not a forecast for a particular month.
    """
    deltas = load_deltas()
    panel = build_panel()
    panel = panel[panel.region_id.isin(region_ids)]

    # Exposure weights for the portfolio-level aggregate. A plain average across
    # regions would let a small book swing the portfolio line as hard as a large
    # one, which is not what a lender looking at total exposure is asking.
    try:
        from portfolio import load_portfolio

        weights = {r.region_id: r.exposure_try for r in load_portfolio(panel)}
    except Exception:  # noqa: BLE001 - the chart is still useful without the DB
        weights = {region: 1.0 for region in region_ids}
    total_weight = sum(weights.get(region, 0.0) for region in region_ids) or 1.0

    def profile(frame: pd.DataFrame) -> dict[str, dict[int, float]]:
        grouped = frame.groupby(["region_id", "month"])["risk_score"].mean()
        by_region = {
            region: {int(month): round(float(value), 1) for (r, month), value in grouped.items() if r == region}
            for region in region_ids
        }
        by_region["portfolio"] = {
            month: round(
                sum(by_region[region].get(month, 0.0) * weights.get(region, 0.0) for region in region_ids)
                / total_weight,
                1,
            )
            for month in range(1, 13)
        }
        return by_region

    series = {"baseline": profile(panel)}
    for scenario in deltas["scenarios"]:
        for horizon in deltas["horizons"]:
            series[f"{scenario}|{horizon}"] = profile(project_panel(panel, deltas, scenario, horizon))

    return {
        "model": deltas["model"],
        "method": deltas["method"],
        "baselinePeriod": deltas["baselinePeriod"],
        "horizons": deltas["horizons"],
        "caveats": scenario_summary(region_ids)["caveats"],
        "series": series,
    }


if __name__ == "__main__":
    import sys

    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    from ingest.regions import REGIONS

    region_ids = [r.id for r in REGIONS]
    profiles = monthly_profiles(region_ids)
    path = ARTIFACTS_DIR / "scenario-projections.json"
    path.write_text(json.dumps(profiles, indent=2), encoding="utf-8")
    print(f"Wrote {path}\n")

    result = scenario_summary(region_ids)
    baseline = result["meanAnnualPeakRisk"]["baseline"]

    print(f"Mean annual peak risk score, {result['model']}, {result['method']}\n")
    header = f"{'region':34s} {'baseline':>9s}"
    combos = [k for k in result["meanAnnualPeakRisk"] if k != "baseline"]
    for combo in combos:
        header += f" {combo.replace('ssp', '').replace('_', '.'):>14s}"
    print(header)

    for region in baseline:
        line = f"{region:34s} {baseline[region]:9.1f}"
        for combo in combos:
            value = result["meanAnnualPeakRisk"][combo].get(region, float("nan"))
            line += f" {value:9.1f} ({value - baseline[region]:+.1f})"
        print(line)
