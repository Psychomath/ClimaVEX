"""Orchestrates real ERA5 ingestion end-to-end: request -> download -> parse
-> write into Postgres as new ClimateSnapshot rows.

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
