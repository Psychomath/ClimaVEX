"""CMIP6 climate projection ingestion via Copernicus CDS — powers the
2030/2050 scenario chart with real model output instead of synthetic curves.

Per Sahil's decision (2026-08-17): pull both SSP2-4.5 (moderate) and
SSP5-8.5 (high-emissions stress case) so we can build the deck's
baseline-vs-stress comparison from real data.

Also queued/async like era5.py — not a fast synchronous call.
"""

from __future__ import annotations

import os
from pathlib import Path

import cdsapi

from .regions import REGIONS, Region, bbox

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts" / "cmip6"

SSP_SCENARIOS = {
    "ssp2_4_5": "Moderate (SSP2-4.5)",
    "ssp5_8_5": "High-emissions stress case (SSP5-8.5)",
}

# A single well-established, commonly-used CMIP6 model — the dataset spans an
# entire multi-model ensemble; picking one keeps requests small and results
# comparable across scenarios instead of averaging incompatible grids.
MODEL = "mpi_esm1_2_lr"

VARIABLES = ["near_surface_air_temperature", "precipitation"]


def get_client() -> cdsapi.Client:
    return cdsapi.Client(url="https://cds.climate.copernicus.eu/api", key=os.environ["CDS_API_KEY"])


def area_for(region: Region) -> list[float]:
    min_lng, min_lat, max_lng, max_lat = bbox(region)
    return [max_lat, min_lng, min_lat, max_lng]


def request_scenario(
    client: cdsapi.Client,
    region: Region,
    experiment: str,
    years: list[str],
) -> Path:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    target = ARTIFACTS_DIR / f"{region.id}-{experiment}.zip"
    client.retrieve(
        "projections-cmip6",
        {
            "temporal_resolution": "monthly",
            "experiment": experiment,
            "variable": VARIABLES,
            "model": MODEL,
            "year": years,
            "month": [f"{m:02d}" for m in range(1, 13)],
            "area": area_for(region),
        },
        str(target),
    )
    return target


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv("../.env")
    client = get_client()

    region = REGIONS[0]
    print(f"Requesting CMIP6 SSP2-4.5 for {region.name}, year 2030 (test request)...")
    path = request_scenario(client, region, "ssp2_4_5", ["2030"])
    print(f"Downloaded to {path}")
