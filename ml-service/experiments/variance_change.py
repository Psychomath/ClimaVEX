"""Measures whether CMIP6 projects a change in INTERANNUAL VARIABILITY, and at
what resolution that change can actually be estimated.

WHY THIS EXISTS. Phase 5's delta-change method transfers the model's change in
the mean and nothing else. Its own docstring flags the consequence: a scenario
that only shifts the mean cannot represent "droughts get more frequent" beyond
what the shifted mean implies, so every tail number -- VaR99 above all --
understates. Fixing that needs a variance ratio per region, and a variance ratio
is only worth applying if it can be distinguished from sampling noise.

That is the question this script answers, before any code applies anything.

THE NOISE FLOOR, WHICH IS THE WHOLE PROBLEM. Each calendar month has ten values
in the historical window and ten in a horizon window. For log(s_future/s_hist)
with n samples on each side, sampling alone gives

    Var[log(s_fut/s_hist)] ~= 1/(2(n-1)) + 1/(2(n-1)) = 1/(n-1)

so at n = 10 the standard deviation is 1/3 -- on a log scale, meaning a ratio of
1.40 or 0.72 is a perfectly ordinary draw when the true ratio is exactly 1. Any
per-month variance ratio read straight off ten values is therefore mostly noise,
and applying it per month would inject that noise into the scenario as if it
were climate.

Two things are tested against that floor:

  1. IS THERE A SIGNAL AT ALL? Average the log-ratio over the 12 calendar months.
     Averaging cuts the standard error to 1/3/sqrt(12) ~= 0.096, so a pooled
     log-ratio beyond about +/-0.19 is two standard errors from "no change".

  2. IS THE PER-MONTH STRUCTURE REAL? If the true variance change were identical
     in every month, the observed spread of the 12 log-ratios would be exactly
     the 1/3 noise floor. Spread materially above that is real seasonal
     structure; spread at or below it means there is nothing there to resolve
     and the pooled figure is the honest estimator.

Precipitation is measured as a COEFFICIENT OF VARIATION ratio rather than a raw
standard-deviation ratio. Its mean shifts under every scenario, and a raw sigma
ratio would fold that mean shift into what is supposed to be a spread
measurement -- rainfall that halves while keeping its shape has a sigma ratio of
0.5 and a CV ratio of 1.0, and the second is the one that describes variability.

Reads only the cached CMIP6 zips, so it needs no CDS credentials.

Run: ml-service/.venv/Scripts/python.exe experiments/variance_change.py
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingest.cmip6 import ARTIFACTS_DIR as CMIP6_DIR  # noqa: E402
from ingest.parse_cmip6 import (  # noqa: E402
    parse_precipitation_monthly,
    parse_temperature_monthly,
)
from ingest.regions import REGIONS  # noqa: E402

BASELINE_YEARS = list(range(2005, 2015))
HORIZON_YEARS = {"2030": list(range(2026, 2036)), "2050": list(range(2046, 2056))}
SCENARIOS = ["ssp2_4_5", "ssp5_8_5"]

VARIABLES = {
    "near_surface_air_temperature": (parse_temperature_monthly, "temperatureC"),
    "precipitation": (parse_precipitation_monthly, "rainfallMmPerDay"),
}

N_PER_WINDOW = 10
# sd of log(s_fut/s_hist) under the null of no variance change, at n = 10 a side.
NOISE_SD = float(np.sqrt(1.0 / (N_PER_WINDOW - 1)))
POOLED_SE = NOISE_SD / np.sqrt(12)


def load(region_id: str, experiment: str, variable: str, years: list[int]) -> list[dict] | None:
    path = CMIP6_DIR / f"{region_id}-{experiment}-{variable}-{years[0]}_{years[-1]}.zip"
    if not path.exists():
        return None
    parser, _ = VARIABLES[variable]
    return parser(path)


def monthly_series(records: list[dict], field: str, years: set[int]) -> dict[int, np.ndarray]:
    """Groups a monthly record list into {calendar month: values across years}."""
    buckets: dict[int, list[float]] = {}
    for record in records:
        if record.get("year") in years:
            buckets.setdefault(record["month"], []).append(record[field])
    return {m: np.asarray(v, dtype=float) for m, v in buckets.items()}


def log_ratios(
    historical: dict[int, np.ndarray],
    future: dict[int, np.ndarray],
    relative: bool,
) -> dict[int, float]:
    """log(spread_future / spread_historical) per calendar month.

    `relative` switches from a standard-deviation ratio to a coefficient-of-
    variation ratio -- see the module docstring on why precipitation needs it.
    """
    out: dict[int, float] = {}
    for month, hist in historical.items():
        fut = future.get(month)
        if fut is None or len(hist) < 3 or len(fut) < 3:
            continue
        sd_hist = float(np.std(hist, ddof=1))
        sd_fut = float(np.std(fut, ddof=1))
        if sd_hist <= 0 or sd_fut <= 0:
            continue
        if relative:
            mean_hist, mean_fut = float(np.mean(hist)), float(np.mean(fut))
            if mean_hist <= 0 or mean_fut <= 0:
                continue
            sd_hist, sd_fut = sd_hist / mean_hist, sd_fut / mean_fut
        out[month] = float(np.log(sd_fut / sd_hist))
    return out


def main() -> None:
    print("CMIP6 interannual variability change -- MPI-ESM1-2-LR, cached requests only\n")
    print(f"Noise floor: sd of log-ratio under no change = {NOISE_SD:.3f} at n={N_PER_WINDOW} a side")
    print(f"Pooled over 12 months, standard error = {POOLED_SE:.3f}")
    print("So a pooled |log-ratio| below ~0.19 is indistinguishable from no change.\n")

    rows: list[dict] = []

    for variable, (_, field) in VARIABLES.items():
        relative = variable == "precipitation"
        label = "CV ratio" if relative else "sigma ratio"
        print("=" * 86)
        print(f"{variable}   ({label})")
        print("=" * 86)
        print(f"{'region':<34s} {'scen':<9s} {'hz':<5s} {'pooled':>8s} {'ratio':>7s} {'spread':>8s} {'excess':>8s}")

        for region in REGIONS:
            historical_records = load(region.id, "historical", variable, BASELINE_YEARS)
            if not historical_records:
                print(f"{region.id:<34s} no cached baseline -- skipped")
                continue
            historical = monthly_series(historical_records, field, set(BASELINE_YEARS))

            for scenario in SCENARIOS:
                span = HORIZON_YEARS["2030"] + HORIZON_YEARS["2050"]
                future_records = load(region.id, scenario, variable, span)
                if not future_records:
                    continue

                for horizon, years in HORIZON_YEARS.items():
                    future = monthly_series(future_records, field, set(years))
                    per_month = log_ratios(historical, future, relative)
                    if len(per_month) < 6:
                        continue

                    values = np.asarray(list(per_month.values()))
                    pooled = float(np.mean(values))
                    spread = float(np.std(values, ddof=1))
                    # How much of the month-to-month spread survives the noise
                    # floor. Negative means the months are MORE alike than
                    # sampling noise alone would make them -- no structure.
                    excess = float(np.sqrt(max(spread**2 - NOISE_SD**2, 0.0)))

                    rows.append(
                        {
                            "variable": variable,
                            "region": region.id,
                            "scenario": scenario,
                            "horizon": horizon,
                            "pooled_log": pooled,
                            "spread": spread,
                            "excess": excess,
                        }
                    )
                    print(
                        f"{region.id:<34s} {scenario:<9s} {horizon:<5s} "
                        f"{pooled:>+8.3f} {np.exp(pooled):>7.2f} {spread:>8.3f} {excess:>8.3f}"
                    )
        print()

    # --- How many of the six regions are actually independent? ---------------
    # Pooling across regions would buy statistical power, but only if the
    # regions carry different climate. At a ~1.9 degree native grid, padded to a
    # 2 degree half-width, neighbouring regions can average the SAME cells.
    print("=" * 86)
    print("DISTINCT CMIP6 SIGNALS AMONG THE SIX REGIONS")
    print("=" * 86)
    signatures: dict[tuple, list[str]] = {}
    for region in REGIONS:
        records = load(region.id, "historical", "near_surface_air_temperature", BASELINE_YEARS)
        if not records:
            continue
        signature = tuple(round(r["temperatureC"], 4) for r in records)
        signatures.setdefault(signature, []).append(region.id)
    for group in signatures.values():
        if len(group) > 1:
            print(f"  IDENTICAL series: {', '.join(group)}")
        else:
            print(f"  distinct: {group[0]}")
    print(f"\n  {len(signatures)} distinct signals from {len(REGIONS)} regions.")
    if len(signatures) < len(REGIONS):
        print("  Regions sharing a series are not independent samples, so pooling across")
        print("  regions buys less power than the region count suggests. It also means the")
        print("  scenario chart cannot distinguish them: any difference it shows between")
        print("  them comes from their observed record, never from the projection.\n")

    # --- Verdict --------------------------------------------------------------
    print("=" * 86)
    print("VERDICT")
    print("=" * 86)

    for variable in VARIABLES:
        subset = [r for r in rows if r["variable"] == variable]
        if not subset:
            continue
        pooled = np.asarray([r["pooled_log"] for r in subset])
        spread = np.asarray([r["spread"] for r in subset])
        excess = np.asarray([r["excess"] for r in subset])

        mean_pooled = float(np.mean(pooled))
        significant = int(np.sum(np.abs(pooled) > 2 * POOLED_SE))
        has_structure = int(np.sum(excess > 0.5 * NOISE_SD))

        print(f"\n{variable}:")
        print(
            f"  pooled log-ratio: mean {mean_pooled:+.3f} (ratio {np.exp(mean_pooled):.2f}), "
            f"range {pooled.min():+.3f}..{pooled.max():+.3f}"
        )
        print(f"  {significant}/{len(subset)} region-scenario-horizons beyond 2 SE of no change")
        print(f"  month-to-month spread: mean {float(np.mean(spread)):.3f} vs {NOISE_SD:.3f} noise floor")
        print(f"  {has_structure}/{len(subset)} show seasonal structure above half the noise floor")

        if significant <= len(subset) * 0.25:
            print("  -> no reliable variance signal; applying a ratio here would add noise, not climate")
        elif has_structure <= len(subset) * 0.25:
            print("  -> real signal, but NO resolvable seasonal structure: use ONE POOLED ratio per")
            print("     region/scenario/horizon, not a per-month ratio")
        else:
            print("  -> signal with seasonal structure: a per-month ratio is defensible")


if __name__ == "__main__":
    main()
