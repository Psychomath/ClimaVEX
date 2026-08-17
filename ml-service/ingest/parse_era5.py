"""Parses downloaded ERA5 NetCDF (zip of instant/accum GRIB-derived files)
into our ClimateIndicators shape.

Unit/scale notes:
- t2m (2m temperature) is Kelvin -> Celsius: subtract 273.15.
- tp (total precipitation) is meters, accumulated per timestep -> mm: *1000,
  summed over the request window.
- swvl1 (volumetric soil water layer 1) is m3/m3 (roughly 0.05 dry to
  0.40-0.50 saturated for typical soils) -> our 0-100 "soilMoisturePct"
  scale is a *relative* moisture-availability index, not literal water
  content (the original seed's Karaman value of 68% wasn't literal volumetric
  content either). Normalized here against generic wilting-point/field-
  capacity constants (0.10/0.40) since we don't have soil-type-specific data
  yet (that's the still-unspecified "soil & land-use" source in PLAN.md) —
  documented approximation, not exact.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import xarray as xr

WILTING_POINT_M3M3 = 0.10
FIELD_CAPACITY_M3M3 = 0.40


def _extract(zip_path: Path) -> Path:
    extract_dir = zip_path.parent / f"{zip_path.stem}-extracted"
    extract_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(extract_dir)
    return extract_dir


def parse_era5_snapshot(zip_path: Path) -> dict:
    extract_dir = _extract(zip_path)
    instant_path = next(extract_dir.glob("*stepType-instant.nc"))
    accum_path = next(extract_dir.glob("*stepType-accum.nc"))

    instant = xr.open_dataset(instant_path)
    accum = xr.open_dataset(accum_path)

    temperature_c = float(instant["t2m"].mean()) - 273.15
    soil_water_m3m3 = float(instant["swvl1"].mean())
    rainfall_mm = float(accum["tp"].sum()) * 1000

    soil_moisture_pct = (soil_water_m3m3 - WILTING_POINT_M3M3) / (FIELD_CAPACITY_M3M3 - WILTING_POINT_M3M3) * 100
    soil_moisture_pct = max(0.0, min(100.0, soil_moisture_pct))

    return {
        "temperatureC": round(temperature_c, 2),
        "rainfallMm": round(rainfall_mm, 2),
        "soilMoisturePct": round(soil_moisture_pct, 1),
    }


def parse_era5_history(zip_path: Path) -> list[dict]:
    """Same unit conversions as parse_era5_snapshot, but grouped by
    (year, month) instead of averaged into one overall number — for a
    multi-month history file from era5.request_region_history().

    Honest limitation: since we only sampled ONE day per month (the 15th,
    see request_region_history), "rainfallMm" here is really "how much rain
    fell on the 15th," used as a stand-in for that month's typical
    precipitation — not a true monthly total. A real production system
    would sample every day and sum properly; we're trading precision for a
    dataset we can actually build in a reasonable time."""
    extract_dir = _extract(zip_path)
    instant_path = next(extract_dir.glob("*stepType-instant.nc"))
    accum_path = next(extract_dir.glob("*stepType-accum.nc"))

    instant = xr.open_dataset(instant_path)
    accum = xr.open_dataset(accum_path)

    # Every timestamp present, deduplicated to its (year, month) — since we
    # sampled one day/month, each group is exactly that one day's 4 readings.
    months_present = sorted({(int(t.dt.year), int(t.dt.month)) for t in instant["valid_time"]})

    results = []
    for year, month in months_present:
        instant_slice = instant.sel(
            valid_time=(instant["valid_time"].dt.year == year) & (instant["valid_time"].dt.month == month)
        )
        accum_slice = accum.sel(
            valid_time=(accum["valid_time"].dt.year == year) & (accum["valid_time"].dt.month == month)
        )

        temperature_c = float(instant_slice["t2m"].mean()) - 273.15
        soil_water_m3m3 = float(instant_slice["swvl1"].mean())
        rainfall_mm = float(accum_slice["tp"].sum()) * 1000

        soil_moisture_pct = (
            (soil_water_m3m3 - WILTING_POINT_M3M3) / (FIELD_CAPACITY_M3M3 - WILTING_POINT_M3M3) * 100
        )
        soil_moisture_pct = max(0.0, min(100.0, soil_moisture_pct))

        results.append(
            {
                "year": year,
                "month": month,
                "temperatureC": round(temperature_c, 2),
                "rainfallMm": round(rainfall_mm, 2),
                "soilMoisturePct": round(soil_moisture_pct, 1),
            }
        )
    return results
