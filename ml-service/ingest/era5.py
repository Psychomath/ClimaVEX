"""ERA5 reanalysis ingestion via Copernicus CDS — our substitute for MGM
(see PLAN.md: MGM is paid/request-based, ERA5 is free and covers Turkey).

ERA5 requests are queued server-side and can take anywhere from under a
minute to tens of minutes depending on CDS load — this is not a fast,
synchronous call like the Sentinel-2 Statistical API. Run this as a
background/scheduled job, not inline with a user-facing request.
"""

from __future__ import annotations

import sys

# Windows' default console codepage (cp1252) can't encode Turkish region
# names (e.g. "İzmir", "Şanlıurfa") — force UTF-8 stdout so prints don't crash.
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import os
from pathlib import Path

import cdsapi

from .regions import REGIONS, Region

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts" / "era5"

# ERA5 variables mapped to our ClimateIndicators shape (src/lib/types.ts):
# 2m_temperature -> temperatureC, total_precipitation -> rainfallMm,
# volumetric_soil_water_layer_1 -> soilMoisturePct (proxy).
VARIABLES = ["2m_temperature", "total_precipitation", "volumetric_soil_water_layer_1"]


def get_client() -> cdsapi.Client:
    return cdsapi.Client(url="https://cds.climate.copernicus.eu/api", key=os.environ["CDS_API_KEY"])


# ERA5's native grid is 0.25° — a region's Sentinel-2-tuned bbox (as small as
# ~0.02°) can crop to zero grid points, which MARS rejects outright. Pad up
# to a safe minimum so at least one real grid cell always falls inside.
ERA5_MIN_HALF_WIDTH_DEG = 0.3


def area_for(region: Region) -> list[float]:
    """CDS area format is [North, West, South, East]."""
    half_width = max(region.half_width_deg, ERA5_MIN_HALF_WIDTH_DEG)
    return [
        region.lat + half_width,
        region.lng - half_width,
        region.lat - half_width,
        region.lng + half_width,
    ]


def request_region(client: cdsapi.Client, region: Region, year: str, month: str, days: list[str]) -> Path:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    target = ARTIFACTS_DIR / f"{region.id}-{year}-{month}.nc"
    client.retrieve(
        "reanalysis-era5-single-levels",
        {
            "product_type": ["reanalysis"],
            "variable": VARIABLES,
            "year": [year],
            "month": [month],
            "day": days,
            "time": ["00:00", "06:00", "12:00", "18:00"],
            "area": area_for(region),
            "data_format": "netcdf",
            "download_format": "unarchived",
        },
        str(target),
    )
    return target


def request_region_history(
    client: cdsapi.Client,
    region: Region,
    years: list[str],
    months: list[str],
    day: str = "15",
) -> Path:
    """One request covering MANY months (even multiple years) at once, by
    passing lists — e.g. years=["2024","2025"], months=["01".."12"] gets 24
    months in a single API call. Samples one representative day per month
    (default the 15th) rather than every day — a real, deliberate simplification:
    full daily resolution for 2 years x 6 regions would be a huge, slow
    download for what a teaching-scale dataset needs."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    target = ARTIFACTS_DIR / f"{region.id}-history-{years[0]}-{years[-1]}.nc"
    client.retrieve(
        "reanalysis-era5-single-levels",
        {
            "product_type": ["reanalysis"],
            "variable": VARIABLES,
            "year": years,
            "month": months,
            "day": [day],
            "time": ["00:00", "06:00", "12:00", "18:00"],
            "area": area_for(region),
            "data_format": "netcdf",
            "download_format": "unarchived",
        },
        str(target),
    )
    return target


def ingest_all(year: str, month: str, days: list[str]) -> dict[str, Path]:
    client = get_client()
    results = {}
    for region in REGIONS:
        print(f"Requesting ERA5 for {region.name}...")
        results[region.id] = request_region(client, region, year, month, days)
    return results


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv("../.env")

    # Most recent available full period within a single month, matching the
    # Sentinel-2 ingestion's ~30-day lookback (kept to one calendar month to
    # avoid the request-shape complexity of spanning a month boundary).
    paths = ingest_all("2026", "08", [f"{d:02d}" for d in range(1, 17)])
    for region_id, path in paths.items():
        print(f"{region_id}: {path}")
