"""Downloads a CMIP6 MULTI-MODEL ENSEMBLE for the monitored regions and converts
it into bias-corrected monthly climate deltas for 2030 and 2050.

WHY AN ENSEMBLE. The first version of this used one model, MPI-ESM1-2-LR, and
that turned out to be the binding limitation on the whole scenario story. With a
single run there is no way to separate a robust climate signal from one
modelling centre's quirk, and Phase 5 walked straight into the consequence:
emissions pathways barely diverge before ~2040, so the 2030 ordering between
SSP2-4.5 and SSP5-8.5 was set by internal variability rather than emissions, and
SSP2-4.5 came out with the LARGER 2030 loss. Five models spanning equilibrium
climate sensitivity ~2.5-5.3 K and five independent centres let the deltas be
reported as an ensemble mean WITH a spread -- see ENSEMBLE_MODELS in
ingest/cmip6.py for why those five and not five others.

The spread is the point as much as the mean. A projection with no disagreement
attached invites more confidence than a climate model can support.

WHY DELTA-CHANGE RATHER THAN RAW MODEL OUTPUT. A global climate model is built
to get the CHANGE right, not the local absolute value. Measured here, not
assumed: MPI-ESM1-2-LR puts Karaman's July at 28.9 C, while ERA5 observes about
24-25 C -- a +4 C warm bias, mostly because the model's ~1.9 degree grid cell
smears a Central Anatolian basin together with its surrounding terrain. Feeding
those absolutes into a risk index calibrated on ERA5 would report a permanent
heatwave in every scenario, including the baseline.

The standard fix, and the one used here, is the delta-change (or "change
factor") method:

    projected_temp[m]   = observed_climatology_temp[m]   + (model_future[m] - model_baseline[m])
    projected_rain[m]   = observed_climatology_rain[m]   * (model_future[m] / model_baseline[m])

The model's systematic bias appears on both sides of the difference and cancels.
Temperature uses an additive delta and precipitation a multiplicative ratio,
which is conventional: an additive rainfall delta can drive a dry month
negative, while a ratio cannot. Each model is bias-corrected against its OWN
baseline before averaging, which is what makes averaging legitimate -- raw
absolutes from different models sit on different grids with different biases and
must never be pooled directly.

ONE REQUEST PER MODEL/EXPERIMENT/VARIABLE, NOT PER REGION. `area` is only a
crop, so asking for the same grid cells once per region wasted 6 requests where
1 does. Turkey is downloaded whole and each region is read out of it locally:
30 requests for five models, where the old shape would have needed 180.

WHAT THIS STILL DOES NOT DO. Delta-change transfers the change in the MEAN. It
carries no change in variability -- and experiments/variance_change.py shows
that change is not estimable from ten-year windows anyway, so it is left as an
explicit assumption in scenarios.py and its consequence is bounded in
experiments/variance_sensitivity.py rather than guessed at.

Periods:
  baseline  historical experiment, 2005-2014
  2030      2026-2035
  2050      2046-2055
Ten-year windows, because a single year of a climate model is weather, not
climate -- picking 2030 alone would report that year's internal variability as
if it were a trend.

Run: ml-service/.venv/Scripts/python.exe build_projections.py  (~20-60 min)
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

from dataset import ARTIFACTS_DIR, build_panel
from ingest.cmip6 import ARTIFACTS_DIR as CMIP6_DIR
from ingest.cmip6 import CMIP6_MIN_HALF_WIDTH_DEG, ENSEMBLE_MODELS, TURKEY_AREA, get_client
from ingest.parse_cmip6 import parse_gridded_monthly
from ingest.regions import REGIONS

PROJECTIONS_DIR = ARTIFACTS_DIR / "projections"

BASELINE_YEARS = [str(y) for y in range(2005, 2015)]
HORIZON_YEARS = {
    "2030": [str(y) for y in range(2026, 2036)],
    "2050": [str(y) for y in range(2046, 2056)],
}
SCENARIOS = ["ssp2_4_5", "ssp5_8_5"]
VARIABLE_FIELDS = {
    "near_surface_air_temperature": "temperatureC",
    "precipitation": "rainfallMmPerDay",
}

# CDS queues requests server-side; 4 concurrent keeps things moving without
# tripping the per-user limit (same figure that worked for the ERA5 backfill).
WORKERS = 4

# A dry month in the baseline can make the precipitation ratio explode --
# 0.01 mm/day rising to 0.3 is a 30x "increase" that is really just model noise
# on a near-zero denominator. Clipped to a range that still admits a genuine
# doubling or halving of rainfall.
MIN_RATIO, MAX_RATIO = 0.25, 3.0
MIN_BASELINE_RAIN_MM_PER_DAY = 0.05

# A model is only carried into the ensemble if it delivered every experiment and
# variable. Averaging a model into 2030 but not 2050 would make the two horizons
# incomparable in a way nothing downstream could detect.
REQUIRED_KEYS_PER_MODEL = (1 + len(SCENARIOS)) * len(VARIABLE_FIELDS)


def _request(args: tuple[str, str, str, list[str]]) -> tuple[str, dict[str, list[dict]] | None]:
    model, experiment, variable, years = args
    key = f"{model}|{experiment}|{variable}"
    # The year span is part of the filename on purpose. Phase 3's exploratory
    # run left behind files named without it that hold a single year, and a
    # resume-if-exists check would have silently reused those as if they were
    # the full multi-decade series. The `-turkey` suffix keeps these clearly
    # apart from the older per-region downloads, which are a different shape.
    target = CMIP6_DIR / f"{model}-{experiment}-{variable}-{years[0]}_{years[-1]}-turkey.zip"

    try:
        # Re-download only what's missing, so an interrupted run resumes cheaply
        # instead of re-queueing every request at CDS.
        if not target.exists():
            client = get_client()
            client.retrieve(
                "projections-cmip6",
                {
                    "temporal_resolution": "monthly",
                    "experiment": experiment,
                    "variable": [variable],
                    "model": model,
                    "year": years,
                    "month": [f"{m:02d}" for m in range(1, 13)],
                    "area": TURKEY_AREA,
                },
                str(target),
            )
        series = parse_gridded_monthly(target, variable, REGIONS, CMIP6_MIN_HALF_WIDTH_DEG)
    except Exception as exc:  # noqa: BLE001 - one failed cell shouldn't kill the run
        print(f"  FAILED {key}: {type(exc).__name__}: {exc}")
        return key, None

    print(f"  {key}: {len(series)} regions x {len(next(iter(series.values())))} months")
    return key, series


def monthly_means(records: list[dict], field: str) -> dict[int, float]:
    """Collapses a multi-year monthly series into a 12-month climatology."""
    buckets: dict[int, list[float]] = {}
    for record in records:
        buckets.setdefault(record["month"], []).append(record[field])
    return {month: float(np.mean(values)) for month, values in buckets.items()}


def model_deltas(raw: dict, model: str) -> dict:
    """Delta-change for ONE model, bias-corrected against its own baseline.

    Returns {region_id: {scenario: {horizon: {temperatureDeltaC, rainfallRatio}}}}.
    """
    historical_temp = raw.get(f"{model}|historical|near_surface_air_temperature")
    historical_rain = raw.get(f"{model}|historical|precipitation")
    if not historical_temp or not historical_rain:
        return {}

    out: dict = {}
    for region in REGIONS:
        baseline_temp = monthly_means(historical_temp[region.id], "temperatureC")
        baseline_rain = monthly_means(historical_rain[region.id], "rainfallMmPerDay")
        region_deltas: dict = {}

        for scenario in SCENARIOS:
            future_temp = raw.get(f"{model}|{scenario}|near_surface_air_temperature")
            future_rain = raw.get(f"{model}|{scenario}|precipitation")
            if not future_temp or not future_rain:
                continue

            scenario_deltas: dict = {}
            for horizon, years in HORIZON_YEARS.items():
                wanted = {int(y) for y in years}
                temp_window = [r for r in future_temp[region.id] if r.get("year") in wanted]
                rain_window = [r for r in future_rain[region.id] if r.get("year") in wanted]
                if not temp_window or not rain_window:
                    continue

                horizon_temp = monthly_means(temp_window, "temperatureC")
                horizon_rain = monthly_means(rain_window, "rainfallMmPerDay")

                scenario_deltas[horizon] = {
                    "temperatureDeltaC": {
                        str(m): round(horizon_temp[m] - baseline_temp[m], 3)
                        for m in sorted(horizon_temp)
                        if m in baseline_temp
                    },
                    "rainfallRatio": {
                        str(m): round(
                            float(
                                np.clip(
                                    horizon_rain[m] / max(baseline_rain[m], MIN_BASELINE_RAIN_MM_PER_DAY),
                                    MIN_RATIO,
                                    MAX_RATIO,
                                )
                            ),
                            3,
                        )
                        for m in sorted(horizon_rain)
                        if m in baseline_rain
                    },
                }
            if scenario_deltas:
                region_deltas[scenario] = scenario_deltas
        out[region.id] = region_deltas
    return out


def combine(per_model: dict[str, dict]) -> tuple[dict, dict]:
    """Ensemble mean of the deltas, plus the across-model spread.

    The mean is what the scenarios consume; the spread is carried beside it so
    the disagreement between models stays visible instead of being averaged into
    a single confident-looking number.
    """
    ensemble: dict = {}
    spread: dict = {}
    models = list(per_model)

    for region in REGIONS:
        ensemble[region.id] = {}
        spread[region.id] = {}
        for scenario in SCENARIOS:
            horizons_out: dict = {}
            horizons_spread: dict = {}
            for horizon in HORIZON_YEARS:
                temps: dict[str, list[float]] = {}
                ratios: dict[str, list[float]] = {}
                for model in models:
                    values = (
                        per_model[model].get(region.id, {}).get(scenario, {}).get(horizon)
                    )
                    if not values:
                        continue
                    for month, value in values["temperatureDeltaC"].items():
                        temps.setdefault(month, []).append(value)
                    for month, value in values["rainfallRatio"].items():
                        ratios.setdefault(month, []).append(value)
                if not temps:
                    continue

                horizons_out[horizon] = {
                    "temperatureDeltaC": {m: round(float(np.mean(v)), 3) for m, v in temps.items()},
                    "rainfallRatio": {m: round(float(np.mean(v)), 3) for m, v in ratios.items()},
                }
                # Spread is reported as the annual-average across-model standard
                # deviation: a per-month figure would be noisier than the signal
                # it describes with only five models.
                horizons_spread[horizon] = {
                    "models": len(models),
                    "temperatureDeltaSdC": round(
                        float(np.mean([np.std(v, ddof=1) for v in temps.values() if len(v) > 1])), 3
                    )
                    if any(len(v) > 1 for v in temps.values())
                    else 0.0,
                    "rainfallRatioSd": round(
                        float(np.mean([np.std(v, ddof=1) for v in ratios.values() if len(v) > 1])), 3
                    )
                    if any(len(v) > 1 for v in ratios.values())
                    else 0.0,
                    "temperatureDeltaMinC": round(float(np.mean([min(v) for v in temps.values()])), 3),
                    "temperatureDeltaMaxC": round(float(np.mean([max(v) for v in temps.values()])), 3),
                }
            if horizons_out:
                ensemble[region.id][scenario] = horizons_out
                spread[region.id][scenario] = horizons_spread
    return ensemble, spread


def main() -> None:
    load_dotenv(Path(__file__).parent.parent / ".env")
    PROJECTIONS_DIR.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[str, str, str, list[str]]] = []
    for model in ENSEMBLE_MODELS:
        for variable in VARIABLE_FIELDS:
            jobs.append((model, "historical", variable, BASELINE_YEARS))
            for scenario in SCENARIOS:
                # One request covers both horizon windows; the years are split
                # apart again at parse time.
                years = HORIZON_YEARS["2030"] + HORIZON_YEARS["2050"]
                jobs.append((model, scenario, variable, years))

    print(f"{len(jobs)} CMIP6 requests across {len(ENSEMBLE_MODELS)} models "
          f"({WORKERS} concurrent, Turkey-wide boxes)\n")
    started = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        raw = dict(pool.map(_request, jobs))
    print(f"\nDownloaded/parsed in {time.time() - started:.0f}s")

    # --- Per-model deltas, then the ensemble ---------------------------------
    per_model: dict[str, dict] = {}
    for model in ENSEMBLE_MODELS:
        delivered = sum(1 for key, value in raw.items() if key.startswith(f"{model}|") and value)
        if delivered < REQUIRED_KEYS_PER_MODEL:
            print(f"  dropping {model}: {delivered}/{REQUIRED_KEYS_PER_MODEL} requests returned")
            continue
        deltas_for_model = model_deltas(raw, model)
        if deltas_for_model:
            per_model[model] = deltas_for_model

    if not per_model:
        raise SystemExit("No model delivered a complete set of requests — nothing to write.")

    print(f"\nEnsemble: {len(per_model)}/{len(ENSEMBLE_MODELS)} models — {', '.join(per_model)}")
    ensemble, spread = combine(per_model)

    # --- Observed climatology the deltas get applied to ----------------------
    panel = build_panel()
    observed: dict[str, dict[str, dict[int, float]]] = {}
    for region in REGIONS:
        rows = panel[panel.region_id == region.id]
        observed[region.id] = {
            "temperatureC": {int(m): float(v) for m, v in rows.groupby("month")["climatology_temp"].first().items()},
            "rainfallMm": {int(m): float(v) for m, v in rows.groupby("month")["climatology_rain"].first().items()},
            "soilMoisturePct": {
                int(m): float(v) for m, v in rows.groupby("month")["climatology_soil"].first().items()
            },
        }

    output = {
        "model": f"{len(per_model)}-model CMIP6 ensemble mean",
        "models": {m: ENSEMBLE_MODELS[m] for m in per_model},
        "method": (
            "delta-change per model (additive for temperature, multiplicative for precipitation), "
            "each bias-corrected against its own baseline, then averaged across models"
        ),
        "baselinePeriod": f"{BASELINE_YEARS[0]}-{BASELINE_YEARS[-1]} (historical experiment)",
        "horizons": {h: f"{y[0]}-{y[-1]}" for h, y in HORIZON_YEARS.items()},
        "scenarios": SCENARIOS,
        "caveats": [
            f"{len(per_model)} models is a small ensemble. The spread is a lower bound on "
            "structural uncertainty, not a confidence interval.",
            "One run per model, so internal variability is not sampled within a model; a "
            "large initial-condition ensemble would be needed for that.",
            "Delta-change transfers the change in the MEAN only; the change in variability is "
            "not estimable from ten-year windows (experiments/variance_change.py) and is "
            "handled as an explicit assumption in scenarios.py instead.",
            "Precipitation ratios are clipped to [0.25, 3.0] to stop near-zero baseline months producing "
            "meaningless multipliers.",
        ],
        "observedClimatology": observed,
        "deltas": ensemble,
        "ensembleSpread": spread,
        "perModelDeltas": per_model,
    }

    path = PROJECTIONS_DIR / "cmip6_deltas.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")

    print(f"\nWrote {path}")
    for region_id in ensemble:
        for scenario, horizons in ensemble[region_id].items():
            for horizon, values in horizons.items():
                temps = list(values["temperatureDeltaC"].values())
                ratios = list(values["rainfallRatio"].values())
                sd = spread[region_id][scenario][horizon]["temperatureDeltaSdC"]
                print(
                    f"  {region_id:34s} {scenario} {horizon}: "
                    f"temp {np.mean(temps):+.2f} C (+/-{sd:.2f} across models), "
                    f"rainfall x{np.mean(ratios):.2f}"
                )


if __name__ == "__main__":
    main()
