"""Downloads CMIP6 projections for the monitored regions and converts them into
bias-corrected monthly climate deltas for 2030 and 2050.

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
negative, while a ratio cannot.

WHAT THIS DOES NOT DO. Delta-change transfers the model's change in the MEAN. It
carries no change in variability, so it cannot say "droughts get more frequent"
beyond what a shifted mean implies. Representing that properly needs quantile
mapping over a multi-model ensemble, which is a much larger piece of work than
this project's scenario chart justifies. Stated here rather than discovered
later.

Periods:
  baseline  historical experiment, 2005-2014
  2030      2026-2035
  2050      2046-2055
Ten-year windows, because a single year of a climate model is weather, not
climate -- picking 2030 alone would report that year's internal variability as
if it were a trend.

Run: ml-service/.venv/Scripts/python.exe build_projections.py  (~20-40 min)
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
from ingest.cmip6 import area_for, get_client
from ingest.parse_cmip6 import parse_precipitation_monthly, parse_temperature_monthly
from ingest.regions import REGIONS, Region

PROJECTIONS_DIR = ARTIFACTS_DIR / "projections"

BASELINE_YEARS = [str(y) for y in range(2005, 2015)]
HORIZON_YEARS = {
    "2030": [str(y) for y in range(2026, 2036)],
    "2050": [str(y) for y in range(2046, 2056)],
}
SCENARIOS = ["ssp2_4_5", "ssp5_8_5"]
VARIABLES = {
    "near_surface_air_temperature": parse_temperature_monthly,
    "precipitation": parse_precipitation_monthly,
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


def _request(args: tuple[Region, str, str, list[str]]) -> tuple[str, list[dict] | None]:
    region, experiment, variable, years = args
    key = f"{region.id}|{experiment}|{variable}"
    # The year span is part of the filename on purpose. Phase 3's exploratory
    # run left behind files named without it that hold a single year, and a
    # resume-if-exists check would have silently reused those as if they were
    # the full multi-decade series.
    target = CMIP6_DIR / f"{region.id}-{experiment}-{variable}-{years[0]}_{years[-1]}.zip"

    try:
        # Re-download only what's missing, so an interrupted run resumes cheaply
        # instead of re-queueing 36 requests at CDS.
        if not target.exists():
            client = get_client()
            client.retrieve(
                "projections-cmip6",
                {
                    "temporal_resolution": "monthly",
                    "experiment": experiment,
                    "variable": [variable],
                    "model": "mpi_esm1_2_lr",
                    "year": years,
                    "month": [f"{m:02d}" for m in range(1, 13)],
                    "area": area_for(region),
                },
                str(target),
            )
        records = VARIABLES[variable](target)
    except Exception as exc:  # noqa: BLE001 - one failed cell shouldn't kill the run
        print(f"  FAILED {key}: {type(exc).__name__}: {exc}")
        return key, None

    print(f"  {key}: {len(records)} monthly values")
    return key, records


def monthly_means(records: list[dict], field: str) -> dict[int, float]:
    """Collapses a multi-year monthly series into a 12-month climatology."""
    buckets: dict[int, list[float]] = {}
    for record in records:
        buckets.setdefault(record["month"], []).append(record[field])
    return {month: float(np.mean(values)) for month, values in buckets.items()}


def main() -> None:
    load_dotenv(Path(__file__).parent.parent / ".env")
    PROJECTIONS_DIR.mkdir(parents=True, exist_ok=True)

    jobs: list[tuple[Region, str, str, list[str]]] = []
    for region in REGIONS:
        for variable in VARIABLES:
            jobs.append((region, "historical", variable, BASELINE_YEARS))
            for scenario in SCENARIOS:
                # One request covers both horizon windows; the years are split
                # apart again at parse time.
                years = HORIZON_YEARS["2030"] + HORIZON_YEARS["2050"]
                jobs.append((region, scenario, variable, years))

    print(f"{len(jobs)} CMIP6 requests ({WORKERS} concurrent)\n")
    started = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        raw = dict(pool.map(_request, jobs))
    print(f"\nDownloaded in {time.time() - started:.0f}s")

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

    # --- Deltas --------------------------------------------------------------
    deltas: dict = {}
    for region in REGIONS:
        historical_temp = raw.get(f"{region.id}|historical|near_surface_air_temperature")
        historical_rain = raw.get(f"{region.id}|historical|precipitation")
        if not historical_temp or not historical_rain:
            print(f"  skipping {region.id}: no baseline")
            continue

        baseline_temp = monthly_means(historical_temp, "temperatureC")
        baseline_rain = monthly_means(historical_rain, "rainfallMmPerDay")
        region_deltas: dict = {}

        for scenario in SCENARIOS:
            future_temp = raw.get(f"{region.id}|{scenario}|near_surface_air_temperature")
            future_rain = raw.get(f"{region.id}|{scenario}|precipitation")
            if not future_temp or not future_rain:
                continue

            scenario_deltas: dict = {}
            for horizon, years in HORIZON_YEARS.items():
                wanted = {int(y) for y in years}
                temp_window = [r for r in future_temp if r.get("year") in wanted]
                rain_window = [r for r in future_rain if r.get("year") in wanted]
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
            region_deltas[scenario] = scenario_deltas
        deltas[region.id] = region_deltas

    output = {
        "model": "MPI-ESM1-2-LR",
        "method": "delta-change (additive for temperature, multiplicative for precipitation)",
        "baselinePeriod": f"{BASELINE_YEARS[0]}-{BASELINE_YEARS[-1]} (historical experiment)",
        "horizons": {h: f"{y[0]}-{y[-1]}" for h, y in HORIZON_YEARS.items()},
        "scenarios": SCENARIOS,
        "caveats": [
            "Single model, not a multi-model ensemble — no spread across model structural uncertainty.",
            "Delta-change transfers the change in the MEAN only; changes in variability, and therefore "
            "in extreme-event frequency beyond what a shifted mean implies, are not represented.",
            "Precipitation ratios are clipped to [0.25, 3.0] to stop near-zero baseline months producing "
            "meaningless multipliers.",
        ],
        "observedClimatology": observed,
        "deltas": deltas,
    }

    path = PROJECTIONS_DIR / "cmip6_deltas.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")

    print(f"\nWrote {path}")
    for region_id, region_deltas in deltas.items():
        for scenario, horizons in region_deltas.items():
            for horizon, values in horizons.items():
                temps = list(values["temperatureDeltaC"].values())
                ratios = list(values["rainfallRatio"].values())
                if temps:
                    print(
                        f"  {region_id:34s} {scenario} {horizon}: "
                        f"temp {np.mean(temps):+.2f} C, rainfall x{np.mean(ratios):.2f}"
                    )


if __name__ == "__main__":
    main()
