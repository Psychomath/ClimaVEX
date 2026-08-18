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
  content either). Normalized against wilting-point/field-capacity, which
  every function below now takes as a PARAMETER rather than a hardcoded
  constant.

  Real per-region values now come from `ingest.soil_properties`
  (SoilGrids texture -> Saxton-Rawls 2006 pedotransfer). The module-level
  DEFAULT_WILTING_POINT_M3M3 / DEFAULT_FIELD_CAPACITY_M3M3 below are ONLY the
  fallback for a region SoilGrids can't be reached for -- they used to be the
  constant applied to every region regardless of soil type, which is a real
  error, not a rounding one: `add_structural_exposure` (dataset.py)
  percentile-ranks raw soil_moisture_pct across all regions, and a sandy soil
  and a clay soil reading the same raw ERA5 swvl1 hold very different amounts
  of water actually available to a plant's roots. Ranking them on one flat
  scale silently assumed they didn't.
"""

from __future__ import annotations

import calendar
import zipfile
from pathlib import Path

import xarray as xr

# Fallback only -- see module docstring. Real values come from
# ingest.soil_properties.load_soil_profiles() per region.
DEFAULT_WILTING_POINT_M3M3 = 0.10
DEFAULT_FIELD_CAPACITY_M3M3 = 0.40


def soil_moisture_pct_from_m3m3(
    soil_water_m3m3: float,
    wilting_point: float = DEFAULT_WILTING_POINT_M3M3,
    field_capacity: float = DEFAULT_FIELD_CAPACITY_M3M3,
) -> float:
    """Shared normalization (see module docstring) — was duplicated inline in
    each parser before the monthly-means parser was added."""
    pct = (soil_water_m3m3 - wilting_point) / (field_capacity - wilting_point) * 100
    return max(0.0, min(100.0, pct))


def _extract(zip_path: Path) -> Path:
    extract_dir = zip_path.parent / f"{zip_path.stem}-extracted"
    extract_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(extract_dir)
    return extract_dir


def parse_era5_snapshot(
    zip_path: Path,
    wilting_point: float = DEFAULT_WILTING_POINT_M3M3,
    field_capacity: float = DEFAULT_FIELD_CAPACITY_M3M3,
) -> dict:
    extract_dir = _extract(zip_path)
    instant_path = next(extract_dir.glob("*stepType-instant.nc"))
    accum_path = next(extract_dir.glob("*stepType-accum.nc"))

    instant = xr.open_dataset(instant_path)
    accum = xr.open_dataset(accum_path)

    temperature_c = float(instant["t2m"].mean()) - 273.15
    soil_water_m3m3 = float(instant["swvl1"].mean())
    rainfall_mm = float(accum["tp"].sum()) * 1000

    soil_moisture_pct = soil_moisture_pct_from_m3m3(soil_water_m3m3, wilting_point, field_capacity)

    return {
        "temperatureC": round(temperature_c, 2),
        "rainfallMm": round(rainfall_mm, 2),
        "soilMoisturePct": round(soil_moisture_pct, 1),
    }


def parse_era5_monthly_means(
    zip_path: Path,
    wilting_point: float = DEFAULT_WILTING_POINT_M3M3,
    field_capacity: float = DEFAULT_FIELD_CAPACITY_M3M3,
) -> list[dict]:
    """Parses ERA5 *monthly means* (era5.request_region_monthly_means) into one
    record per calendar month.

    The precipitation unit differs from the hourly product and is the easiest
    thing in this file to get wrong: for monthly_averaged_reanalysis, `tp` is
    the mean *daily* accumulation in metres/day, NOT a monthly total and NOT
    an hourly rate. The month's total is therefore:

        tp [m/day] * 1000 [mm/m] * days_in_that_month

    Verified against Karaman June/July 2024 (7.0mm / 5.3mm) -- correctly low
    for a Central Anatolian summer, and it would have been ~30x too large if
    the value were an hourly rate, or ~30x too small if it were already a
    monthly total. Leap years are handled by calendar.monthrange, which is why
    the day count is computed per month rather than assumed to be 30.
    """
    extract_dir = _extract(zip_path)
    # Monthly means arrive in two files by step type: "avgua" (average of
    # instantaneous fields -> t2m, swvl1) and "avgad" (average of daily
    # accumulations -> tp). Different names from the hourly product's
    # instant/accum files, same underlying split.
    instant_path = next(extract_dir.glob("*stepType-avgua.nc"))
    accum_path = next(extract_dir.glob("*stepType-avgad.nc"))

    instant = xr.open_dataset(instant_path)
    accum = xr.open_dataset(accum_path)

    results = []
    for i in range(instant.sizes["valid_time"]):
        timestamp = instant["valid_time"].values[i]
        year = int(str(timestamp)[:4])
        month = int(str(timestamp)[5:7])
        days_in_month = calendar.monthrange(year, month)[1]

        temperature_c = float(instant["t2m"].isel(valid_time=i).mean()) - 273.15
        soil_water_m3m3 = float(instant["swvl1"].isel(valid_time=i).mean())
        rainfall_mm = float(accum["tp"].isel(valid_time=i).mean()) * 1000 * days_in_month

        results.append(
            {
                "year": year,
                "month": month,
                "temperatureC": round(temperature_c, 2),
                "rainfallMm": round(rainfall_mm, 2),
                "soilMoisturePct": round(
                    soil_moisture_pct_from_m3m3(soil_water_m3m3, wilting_point, field_capacity), 1
                ),
            }
        )
    return sorted(results, key=lambda r: (r["year"], r["month"]))


def parse_era5_history(
    zip_path: Path,
    wilting_point: float = DEFAULT_WILTING_POINT_M3M3,
    field_capacity: float = DEFAULT_FIELD_CAPACITY_M3M3,
) -> list[dict]:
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

        soil_moisture_pct = soil_moisture_pct_from_m3m3(soil_water_m3m3, wilting_point, field_capacity)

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
