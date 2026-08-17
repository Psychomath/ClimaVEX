"""ERA5 reanalysis ingestion via Copernicus CDS — our substitute for MGM
(see PLAN.md: MGM is paid/request-based, ERA5 is free and covers Turkey).

ERA5 requests are queued server-side and can take anywhere from under a
minute to tens of minutes depending on CDS load — this is not a fast,
synchronous call like the Sentinel-2 Statistical API. Run this as a
background/scheduled job, not inline with a user-facing request.
"""

from __future__ import annotations

import os
from pathlib import Path

import cdsapi

from .regions import REGIONS, Region, bbox

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts" / "era5"

# ERA5 variables mapped to our ClimateIndicators shape (src/lib/types.ts):
# 2m_temperature -> temperatureC, total_precipitation -> rainfallMm,
# volumetric_soil_water_layer_1 -> soilMoisturePct (proxy).
VARIABLES = ["2m_temperature", "total_precipitation", "volumetric_soil_water_layer_1"]


def get_client() -> cdsapi.Client:
    return cdsapi.Client(url="https://cds.climate.copernicus.eu/api", key=os.environ["CDS_API_KEY"])


def area_for(region: Region) -> list[float]:
    """CDS area format is [North, West, South, East]."""
    min_lng, min_lat, max_lng, max_lat = bbox(region)
    return [max_lat, min_lng, min_lat, max_lng]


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


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv

    load_dotenv("../.env")
    client = get_client()

    # Test request: one region, a handful of recent days, to validate the
    # request shape before submitting all 6 regions.
    region = REGIONS[0]
    print(f"Requesting ERA5 for {region.name}...")
    path = request_region(client, region, "2026", "07", [f"{d:02d}" for d in range(20, 26)])
    print(f"Downloaded to {path}")
