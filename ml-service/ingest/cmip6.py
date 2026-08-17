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

# A single well-established, commonly-used CMIP6 model — the dataset spans an
# entire multi-model ensemble; picking one keeps requests small and results
# comparable across scenarios instead of averaging incompatible grids.
MODEL = "mpi_esm1_2_lr"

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
