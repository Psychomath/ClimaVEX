"""Orchestrates real ERA5 ingestion end-to-end: request -> download -> parse
-> write into Postgres as new ClimateSnapshot rows.

SUPERSEDED, kept only for reference. This predates the fix documented in
run_full_ingestion.py's docstring: it samples a partial window from the
hourly product rather than a complete calendar month of monthly means, which
is the training/serving skew that produced nonsense scores (three regions at
risk level 5 simultaneously). `run_full_ingestion.py` is what Airflow actually
schedules. Not deleted outright since nothing currently imports it and
deleting working code the reader hasn't been asked to remove is its own kind
of risk; flagged here so nobody mistakes it for the live path.

Run: ml-service/.venv/Scripts/python.exe -m ingest.run_era5_ingestion
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from dotenv import load_dotenv

load_dotenv("../.env")

from .era5 import ingest_all  # noqa: E402
from .parse_era5 import parse_era5_snapshot  # noqa: E402
from .write_snapshot import write_era5_results  # noqa: E402


def main() -> None:
    print("Requesting ERA5 for all 6 regions (this takes several minutes)...")
    paths = ingest_all("2026", "08", [f"{d:02d}" for d in range(1, 17)])

    print("Parsing downloaded NetCDF files...")
    indicators = {}
    for region_id, path in paths.items():
        indicators[region_id] = parse_era5_snapshot(path)
        print(f"  {region_id}: {indicators[region_id]}")

    print("Writing to Postgres...")
    written = write_era5_results(indicators)
    print(f"Wrote new ClimateSnapshot rows (real ERA5 weather) for: {written}")


if __name__ == "__main__":
    main()
