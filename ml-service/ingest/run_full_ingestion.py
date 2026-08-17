"""The single entry point for a full ingestion cycle: Sentinel-2 (NDVI) +
ERA5 (weather), merged into ONE combined, validated ClimateSnapshot row per
region — not two separate partial rows. This is what Airflow schedules
weekly (see airflow/dags/climavex_ingestion_dag.py).

Run manually: ml-service/.venv/Scripts/python.exe -m ingest.run_full_ingestion
"""

from __future__ import annotations

import sys
from datetime import date, timedelta

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from dotenv import load_dotenv

load_dotenv("../.env")

from .era5 import ingest_all as era5_ingest_all  # noqa: E402
from .parse_era5 import parse_era5_snapshot  # noqa: E402
from .sentinel2 import ingest_all as sentinel2_ingest_all  # noqa: E402
from .write_snapshot import build_ndvi_updates, write_partial_updates  # noqa: E402


def merge(*update_dicts: dict[str, dict]) -> dict[str, dict]:
    merged: dict[str, dict] = {}
    for updates in update_dicts:
        for region_id, fields in updates.items():
            merged.setdefault(region_id, {}).update(fields)
    return merged


def main() -> None:
    print("=== ClimaVex full ingestion cycle ===")

    print("\n[1/3] Sentinel-2 NDVI...")
    ndvi_results = sentinel2_ingest_all(days_back=30)
    ndvi_updates = build_ndvi_updates(ndvi_results)
    print(f"  {len(ndvi_updates)}/{len(ndvi_results)} regions succeeded")

    print("\n[2/3] ERA5 weather...")
    # Most recent full week, single calendar month to avoid the
    # month-boundary request complexity noted in era5.py.
    today = date.today()
    start = today - timedelta(days=7)
    if start.month != today.month:
        # Straddles a month boundary — just use the current month's days so
        # far rather than complicating the request shape for one edge case.
        start = today.replace(day=1)
    days = [f"{d:02d}" for d in range(start.day, today.day + 1)]
    era5_paths = era5_ingest_all(str(today.year), f"{today.month:02d}", days)

    era5_updates = {}
    for region_id, path in era5_paths.items():
        try:
            era5_updates[region_id] = parse_era5_snapshot(path)
        except Exception as e:  # noqa: BLE001 — log and continue, one bad file shouldn't fail the run
            print(f"  WARNING: failed to parse ERA5 for {region_id}: {e}")
    print(f"  {len(era5_updates)}/{len(era5_paths)} regions succeeded")

    print("\n[3/3] Merging and writing combined snapshots to Postgres...")
    combined = merge(ndvi_updates, era5_updates)
    written = write_partial_updates(combined)
    print(f"  Wrote combined snapshots for: {written}")

    missing = [r for r in ndvi_results if r not in written]
    if missing:
        print(f"  Regions with no data written this cycle: {missing}")

    print("\n=== Ingestion cycle complete ===")


if __name__ == "__main__":
    main()
