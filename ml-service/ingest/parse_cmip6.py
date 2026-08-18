"""Parses downloaded CMIP6 projection files (one zip per variable — see
cmip6.py's module docstring for why) into monthly time series.

This is intentionally NOT wired into the scenario_points table yet. Turning
"12 months of raw temperature + precipitation" into the deck's 0-100
baseline/dry-season-stress/flood-shock/mitigation risk-score chart is a
modeling decision (how do rainfall and temperature combine into a risk
score? what does "mitigation" even mean against a raw climate projection,
which has no policy-intervention concept?) — the same category of transform
Phase 4's model does, not a ingestion detail. That belongs in Phase 5
(financial/Monte Carlo integration) with real thought behind the formula,
not an ad-hoc guess bolted on here. This module stops at "real, parsed,
verified monthly climate values" and leaves the scoring to that phase.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import xarray as xr


GRIDDED_VARIABLES = {
    # CDS name -> (netCDF prefix, netCDF variable, output field, converter)
    "near_surface_air_temperature": ("tas", "tas", "temperatureC", lambda v: v - 273.15),
    "precipitation": ("pr", "pr", "rainfallMmPerDay", lambda v: v * 86400.0),
}


def _region_mean(data, region, half_width: float):
    """Mean over the grid cells covering a region, from a Turkey-wide field.

    Two things this has to survive, both of which produce silently wrong numbers
    rather than errors:

      LATITUDE ORDER. Several CMIP6 grids are stored north-to-south. xarray's
      `slice` follows the stored order, so a south-to-north slice on a
      descending axis selects NOTHING and returns an empty array. Sorting first
      makes the slice direction-independent.

      A BOX THAT FALLS BETWEEN CELLS. On a coarse grid a small region can miss
      every cell centre, which again yields an empty selection rather than a
      complaint. Falling back to the single nearest cell keeps the region in the
      ensemble; dropping it would quietly shrink the portfolio instead.
    """
    field = data.sortby("lat").sortby("lon")
    box = field.sel(
        lat=slice(region.lat - half_width, region.lat + half_width),
        lon=slice(region.lng - half_width, region.lng + half_width),
    )
    if box.sizes.get("lat", 0) == 0 or box.sizes.get("lon", 0) == 0:
        return field.sel(lat=region.lat, lon=region.lng, method="nearest")
    return box.mean(dim=["lat", "lon"])


def parse_gridded_monthly(zip_path: Path, variable: str, regions, half_width: float) -> dict[str, list[dict]]:
    """Parses ONE Turkey-wide download into a per-region monthly series.

    Returns {region_id: [{year, month, <field>}, ...]}. This is the multi-region
    counterpart of the single-region parsers below: same output shape, but every
    region is read out of a single file instead of one download each.
    """
    import xarray as xr

    prefix, netcdf_name, out_field, convert = GRIDDED_VARIABLES[variable]
    extract_dir = _extract(zip_path)
    nc_path = next(extract_dir.glob(f"{prefix}_*.nc"))
    dataset = xr.open_dataset(nc_path)
    data = dataset[netcdf_name]

    series: dict[str, list[dict]] = {}
    for region in regions:
        monthly = _region_mean(data, region, half_width)
        series[region.id] = [
            {
                "year": int(t.dt.year),
                "month": int(t.dt.month),
                out_field: round(float(convert(float(v))), 3),
            }
            for t, v in zip(monthly["time"], monthly.values)
        ]
    return series


def _extract(zip_path: Path) -> Path:
    extract_dir = zip_path.parent / f"{zip_path.stem}-extracted"
    extract_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(extract_dir)
    return extract_dir


def parse_temperature_monthly(zip_path: Path) -> list[dict]:
    """Returns [{year, month: 1-12, temperatureC: float}, ...] — regional mean
    per month.

    `year` matters as soon as a request spans more than one year: a multi-decade
    file has many entries for month 7, and without the year there is no way to
    separate a 2030 window from a 2050 one. The first version of this function
    dropped it, which was harmless for the single-year Phase 3 test and wrong
    for anything else.
    """
    extract_dir = _extract(zip_path)
    nc_path = next(extract_dir.glob("tas_*.nc"))
    ds = xr.open_dataset(nc_path)
    monthly_mean = ds["tas"].mean(dim=["lat", "lon"])
    return [
        {"year": int(t.dt.year), "month": int(t.dt.month), "temperatureC": round(float(v) - 273.15, 2)}
        for t, v in zip(monthly_mean["time"], monthly_mean.values)
    ]


def parse_precipitation_monthly(zip_path: Path) -> list[dict]:
    """Returns [{year, month: 1-12, rainfallMmPerDay: float}, ...] — regional
    mean per month. Raw units are kg/m2/s (~mm/s); converted to mm/day, the more
    interpretable unit — NOT summed into a monthly total here (that needs
    each month's day-count, easy to get wrong; leave that to whoever
    consumes this for the actual monthly-total calculation).

    See parse_temperature_monthly on why `year` is included."""
    extract_dir = _extract(zip_path)
    nc_path = next(extract_dir.glob("pr_*.nc"))
    ds = xr.open_dataset(nc_path)
    monthly_mean = ds["pr"].mean(dim=["lat", "lon"])
    return [
        {"year": int(t.dt.year), "month": int(t.dt.month), "rainfallMmPerDay": round(float(v) * 86400, 3)}
        for t, v in zip(monthly_mean["time"], monthly_mean.values)
    ]
