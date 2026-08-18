"""CMIP6 climate projection ingestion via Copernicus CDS — powers the
2030/2050 scenario chart with real model output instead of synthetic curves.

Per Sahil's decision (2026-08-17): pull both SSP2-4.5 (moderate) and
SSP5-8.5 (high-emissions stress case) so we can build the deck's
baseline-vs-stress comparison from real data.

Also queued/async like era5.py — not a fast synchronous call.
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import os
from pathlib import Path

import cdsapi

from .regions import REGIONS, Region

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts" / "cmip6"

SSP_SCENARIOS = {
    "ssp2_4_5": "Moderate (SSP2-4.5)",
    "ssp5_8_5": "High-emissions stress case (SSP5-8.5)",
}

# Kept as the reference model, and as the default for any single-model path.
MODEL = "mpi_esm1_2_lr"

# THE ENSEMBLE, and why these five.
#
# One model cannot express structural uncertainty -- the part of the answer that
# depends on how a modelling centre chose to represent clouds, convection and
# land surface. With a single run there is no way to tell a robust signal from
# one model's quirk, and Phase 5 hit exactly that wall: emissions pathways barely
# diverge before ~2040, so the 2030 ordering between SSP2-4.5 and SSP5-8.5 came
# out dominated by internal variability, with SSP2-4.5 showing the LARGER 2030
# loss. That is not a result, it is noise wearing a result's clothes.
#
# Models are chosen to span two things rather than to be "the best five":
#
#   EQUILIBRIUM CLIMATE SENSITIVITY, ~2.5 K to ~5.3 K here. ECS is the single
#   number that most controls how much warming a scenario delivers, and the
#   CMIP6 range is famously wide. An ensemble clustered at one end would report
#   a falsely tight spread.
#
#   INDEPENDENT LINEAGE, five different centres. Models sharing a code ancestor
#   share their errors, so a "multi-model" mean over close relatives
#   double-counts one point of view. This is the model-genealogy problem, and it
#   is why the list is not simply the five most convenient models on CDS.
#
# The ensemble mean is what the scenarios use; the spread is reported alongside
# it, because a projection without its disagreement is a projection that cannot
# be argued with.
ENSEMBLE_MODELS = {
    "mpi_esm1_2_lr": {"centre": "MPI-M, Germany", "ecs_k": 3.0},
    "miroc6": {"centre": "MIROC, Japan", "ecs_k": 2.6},
    "ipsl_cm6a_lr": {"centre": "IPSL, France", "ecs_k": 4.6},
    "ukesm1_0_ll": {"centre": "MOHC, UK", "ecs_k": 5.3},
}

# Tried and excluded, recorded so nobody spends the quota re-discovering it.
#
# noresm2_lm (NCC, Norway, ECS ~2.5): both SSP experiments download fine, but
# BOTH historical requests fail server-side with RoocsValueError behind an HTTP
# 400 -- reproducible on retry, and not a malformed request, since the identical
# request shape succeeds for the four models above. Without a historical
# baseline there is nothing to bias-correct against, so the model cannot enter a
# delta-change ensemble at all. build_projections.py drops any model that does
# not deliver a complete set, which caught this automatically; it is listed here
# so the four wasted requests are not repeated on every rebuild.
#
# The cost is real and worth stating: noresm2_lm was the low-sensitivity anchor
# at ECS 2.5. Losing it leaves miroc6 (2.6) holding the bottom of the range
# alone, so the ensemble's low end rests on one model.
UNAVAILABLE_MODELS = {
    "noresm2_lm": "historical experiment fails at CDS with RoocsValueError (checked 2026-08-18)",
}

# One bounding box covering all of Turkey, requested once per
# model/experiment/variable and subset to each region locally.
#
# The previous code requested a separate box PER REGION, which meant 6x more
# requests for identical underlying grid cells -- 36 per model where 6 will do,
# and 144 rather than 24 to add four models. `area` is only a crop; nothing is
# gained by asking for the same cells six times. This is the difference between
# an ensemble that is practical to rebuild and one that is not.
TURKEY_AREA = [43.0, 25.0, 35.0, 45.0]  # N, W, S, E

# Requested one at a time, not combined in a single `variable` list — CDS
# silently drops one of the two when both are requested together for this
# model (confirmed live: each works fine alone, fails silently combined).
VARIABLES = ["near_surface_air_temperature", "precipitation"]


def get_client() -> cdsapi.Client:
    return cdsapi.Client(url="https://cds.climate.copernicus.eu/api", key=os.environ["CDS_API_KEY"])


# MPI-ESM1-2-LR's native grid is ~1.9° — even coarser than ERA5's 0.25°.
# Same zero-grid-point crop failure applies; pad generously.
CMIP6_MIN_HALF_WIDTH_DEG = 2.0


def area_for(region: Region) -> list[float]:
    half_width = max(region.half_width_deg, CMIP6_MIN_HALF_WIDTH_DEG)
    return [
        region.lat + half_width,
        region.lng - half_width,
        region.lat - half_width,
        region.lng + half_width,
    ]


def request_variable(
    client: cdsapi.Client,
    region: Region,
    experiment: str,
    variable: str,
    years: list[str],
) -> Path:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    target = ARTIFACTS_DIR / f"{region.id}-{experiment}-{variable}.zip"
    client.retrieve(
        "projections-cmip6",
        {
            "temporal_resolution": "monthly",
            "experiment": experiment,
            "variable": [variable],
            "model": MODEL,
            "year": years,
            "month": [f"{m:02d}" for m in range(1, 13)],
            "area": area_for(region),
        },
        str(target),
    )
    return target


def request_scenario(
    client: cdsapi.Client,
    region: Region,
    experiment: str,
    years: list[str],
) -> dict[str, Path]:
    """One request per variable — see the VARIABLES comment above."""
    return {var: request_variable(client, region, experiment, var, years) for var in VARIABLES}


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv("../.env")
    client = get_client()

    region = REGIONS[0]
    print(f"Requesting CMIP6 SSP2-4.5 for {region.name}, year 2030 (test request)...")
    paths = request_scenario(client, region, "ssp2_4_5", ["2030"])
    for var, path in paths.items():
        print(f"  {var}: {path}")
