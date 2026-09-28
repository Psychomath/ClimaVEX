"""Backfills the multi-year historical archive the risk model is trained on.

This is the reproducible replacement for the ad-hoc commands that produced the
first (19-month, 6-region) history in artifacts/sentinel2_history.json and
artifacts/era5_history.json. Those files were built by hand at a REPL and could
not be regenerated from the repo, which is a real problem for a dataset that
feeds a model: if you can't rebuild the inputs, you can't audit the outputs.

What it fetches, per region in ingest.regions.TRAINING_REGIONS (18 regions --
the 6 product regions plus 12 training-only ones):
  - Sentinel-2 NDVI, one Statistical API call per region, monthly buckets
    (P1M) across the whole window. ~4s per region.
  - ERA5 monthly means (temperature / precipitation / soil moisture), one CDS
    request per region across the whole window. ~1-3 min per region, so these
    run on a small thread pool -- CDS queues requests server-side and handles
    a handful of concurrent ones fine, while 18 sequential requests would take
    the better part of an hour of pure waiting.

Soil moisture is normalized per region against REAL wilting-point/field-
capacity values (ingest/soil_properties.py: SoilGrids texture -> Saxton-Rawls
2006 pedotransfer), not the flat 0.10/0.40 constant every region used to
share. Run `python -m ingest.soil_properties` first if
artifacts/soil_profiles.json doesn't exist yet -- this will fall back to the
flat constant per-region (loudly, in its own output) if that file is missing.

Window: 2018-01 to 2026-07. The start is bounded by Sentinel-2 L2A, whose
global archive begins in 2017 and is only reliably dense from 2018. ERA5 goes
back to 1940 and could supply a far longer climatology on its own, but a row
needs BOTH sources, so the common window is what matters.

Outputs (artifacts/history/, both git-ignored like the rest of artifacts/):
  sentinel2_ndvi.json  {region_id: [{year, month, ndvi}, ...]}
  era5_monthly.json    {region_id: [{year, month, temperatureC, rainfallMm,
                                     soilMoisturePct}, ...]}

Run: ml-service/.venv/Scripts/python.exe build_history.py
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from ingest.era5 import get_client, request_region_monthly_means
from ingest.era5_soil_layers import main as fetch_soil_layers
from ingest.parse_era5 import parse_era5_monthly_means
from ingest.regions import TRAINING_REGIONS, Region
from ingest.sentinel2 import get_access_token, get_ndvi_history
from ingest.soil_properties import load_soil_profiles, wilting_point_and_field_capacity

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"
HISTORY_DIR = ARTIFACTS_DIR / "history"

START = date(2018, 1, 1)
# EXCLUSIVE end: the first day of the month AFTER the last one we want. A P1M
# aggregation bucket beginning on the 1st runs to the 1st of the next month, so
# an end of 2026-07-31 cannot contain July's bucket and the Statistical API
# drops it -- returning HTTP 200 with fewer buckets rather than an error. The
# first version of this file used the 31st and silently lost the final month of
# every region's NDVI history.
END = date(2026, 8, 1)
LAST_MONTH = (2026, 7)
YEARS = [str(y) for y in range(START.year, END.year + 1)]

# CDS accepts concurrent requests but throttles per-user; 4 keeps all 18
# moving without tripping the queue limit.
ERA5_WORKERS = 4


def fetch_ndvi_history() -> dict[str, list[dict]]:
    token = get_access_token()
    out: dict[str, list[dict]] = {}

    for region in TRAINING_REGIONS:
        try:
            response = get_ndvi_history(region, token, START, END)
        except Exception as exc:  # noqa: BLE001 - one bad region shouldn't kill the run
            print(f"  {region.name}: FAILED ({type(exc).__name__}: {exc})")
            out[region.id] = []
            continue

        months = []
        for bucket in response.get("data", []):
            # Buckets with no usable scene (all-cloud months, or gaps in the
            # archive) come back without an "outputs" key rather than as an
            # error -- skip them instead of writing a null NDVI, so a missing
            # month stays visibly missing downstream.
            outputs = bucket.get("outputs")
            if not outputs:
                continue
            stats = outputs["default"]["bands"]["B0"]["stats"]
            if stats.get("sampleCount", 0) == stats.get("noDataCount", 0):
                continue
            interval_start = bucket["interval"]["from"]
            months.append(
                {
                    "year": int(interval_start[:4]),
                    "month": int(interval_start[5:7]),
                    "ndvi": round(float(stats["mean"]), 4),
                }
            )

        months.sort(key=lambda m: (m["year"], m["month"]))
        out[region.id] = months
        print(f"  {region.name}: {len(months)} months")

    return out


def _fetch_one_era5(region: Region, soil_profiles: dict) -> tuple[str, list[dict]]:
    # One client per thread: cdsapi.Client holds request state, so sharing a
    # single instance across threads would interleave polling for different
    # requests onto the same connection.
    client = get_client()
    wilting_point, field_capacity = wilting_point_and_field_capacity(region.id, soil_profiles)
    try:
        path = request_region_monthly_means(client, region, YEARS)
        records = parse_era5_monthly_means(path, wilting_point, field_capacity)
    except Exception as exc:  # noqa: BLE001
        print(f"  {region.name}: FAILED ({type(exc).__name__}: {exc})")
        return region.id, []

    # The window ends mid-2026, but a whole-years request returns all 12
    # months of 2026; ERA5 has no data for months that haven't happened, and
    # CDS silently omits them rather than erroring (a real behaviour we hit
    # during the first history build). Trim to the requested window either way.
    records = [r for r in records if (r["year"], r["month"]) <= LAST_MONTH]
    print(f"  {region.name}: {len(records)} months")
    return region.id, records


def fetch_era5_history() -> dict[str, list[dict]]:
    soil_profiles = load_soil_profiles()
    with ThreadPoolExecutor(max_workers=ERA5_WORKERS) as pool:
        results = list(pool.map(lambda r: _fetch_one_era5(r, soil_profiles), TRAINING_REGIONS))
    return dict(results)


def main() -> None:
    load_dotenv(Path(__file__).parent.parent / ".env")
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Window: {START} to {END} ({len(TRAINING_REGIONS)} regions)\n")

    print("=== Sentinel-2 NDVI ===")
    t0 = time.time()
    ndvi = fetch_ndvi_history()
    (HISTORY_DIR / "sentinel2_ndvi.json").write_text(json.dumps(ndvi, indent=2), encoding="utf-8")
    print(f"  -> {sum(len(v) for v in ndvi.values())} region-months in {time.time() - t0:.0f}s\n")

    print(f"=== ERA5 monthly means ({ERA5_WORKERS} concurrent) ===")
    t0 = time.time()
    era5 = fetch_era5_history()
    (HISTORY_DIR / "era5_monthly.json").write_text(json.dumps(era5, indent=2), encoding="utf-8")
    print(f"  -> {sum(len(v) for v in era5.values())} region-months in {time.time() - t0:.0f}s\n")

    # Raw soil water per layer -- the drought forecast's target (root zone) and
    # soil inputs. After era5_monthly.json on purpose: it refuses to write unless
    # its layer 1 reproduces that file, so the two can never silently diverge.
    print("=== ERA5 soil layers (drought-forecast target) ===")
    fetch_soil_layers()
    print()

    print(f"Written to {HISTORY_DIR}")


if __name__ == "__main__":
    main()
