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
