"""Replaces the app's seeded risk scores with values computed from real data.

Until now every risk score in the dashboard came from prisma/seed.ts, which
carries the numbers printed in the pitch deck. They were placeholders standing
in for a model that didn't exist yet. This writes the real thing: for each of
the 6 monitored regions, a ClimateSnapshot per month of actual Sentinel-2 and
ERA5 history, and a RiskScore per month computed by the multi-hazard index in
dataset.py.

WHAT IT CHANGES IN THE DATABASE, explicitly, because it does delete rows:
  - DELETES every risk_scores row for the 6 monitored regions. These are the
    seeded deck numbers plus anything this script wrote before, and they are
    regenerable at any time (`pnpm db:seed` restores the seeded ones, this
    script restores the computed ones). Nothing else is touched.
  - INSERTS climate_snapshots rows only for months that don't already have
    one, so the real rows written by the live Phase 3 ingestion runs are left
    exactly as they are.

The result is that the dashboard stops showing hand-picked numbers and starts
showing a score traceable to a satellite pass and a reanalysis field, with 8
years of history behind it instead of a single seeded row.

Run: ml-service/.venv/Scripts/python.exe backfill_db.py
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from dataset import build_panel
from ingest.regions import REGIONS
from ingest.write_snapshot import get_connection

PRODUCT_REGION_IDS = [region.id for region in REGIONS]


def main() -> None:
    load_dotenv(Path(__file__).parent.parent / ".env")

    panel = build_panel()
    panel = panel[panel.region_id.isin(PRODUCT_REGION_IDS)].sort_values(["region_id", "date"])
    print(f"{len(panel)} region-months for {panel.region_id.nunique()} monitored regions")
    print(f"{panel.date.min():%Y-%m} to {panel.date.max():%Y-%m}\n")

    connection = get_connection()
    inserted_snapshots = 0
    inserted_scores = 0

    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    'DELETE FROM risk_scores WHERE "regionId" = ANY(%s)',
                    (PRODUCT_REGION_IDS,),
                )
                print(f"Deleted {cursor.rowcount} existing risk_scores rows (seeded deck numbers)")

                # Months that already have a snapshot, so live-ingested rows
                # aren't duplicated by this backfill.
                cursor.execute(
                    """
                    SELECT "regionId", date_trunc('month', "recordedAt")
                    FROM climate_snapshots
                    WHERE "regionId" = ANY(%s)
                    """,
                    (PRODUCT_REGION_IDS,),
                )
                existing = {(region_id, month.year, month.month) for region_id, month in cursor.fetchall()}

                for row in panel.itertuples():
                    # Dated to the 15th: these are monthly aggregates, and a
                    # mid-month timestamp reads correctly whichever way the UI
                    # rounds. UTC to match every other timestamp in the schema.
                    recorded_at = datetime(row.year, row.month, 15, 12, 0, tzinfo=timezone.utc)
                    key = (row.region_id, row.year, row.month)

                    if key not in existing:
                        cursor.execute(
                            """
                            INSERT INTO climate_snapshots
                                (id, "regionId", "rainfallMm", "temperatureC", "soilMoisturePct",
                                 "vegetationIndex", "droughtIndex", "floodExposure", "recordedAt")
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                f"hist-{row.region_id}-{row.year}-{row.month:02d}",
                                row.region_id,
                                round(float(row.rainfall_mm), 2),
                                round(float(row.temperature_c), 2),
                                round(float(row.soil_moisture_pct), 1),
                                round(float(row.vegetation_index), 4),
                                int(round(row.drought_index)),
                                int(round(row.flood_exposure)),
                                recorded_at,
                            ),
                        )
                        inserted_snapshots += 1

                    cursor.execute(
                        """
                        INSERT INTO risk_scores
                            (id, "regionId", score, level, drought, flood, soil, "yieldRisk", "recordedAt")
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            f"idx-{row.region_id}-{row.year}-{row.month:02d}",
                            row.region_id,
                            int(round(row.risk_score)),
                            int(row.risk_level),
                            int(round(row.drought_index)),
                            int(round(row.flood_exposure)),
                            int(round(row.soil_deficit)),
                            int(round(row.vegetation_stress)),
                            recorded_at,
                        ),
                    )
                    inserted_scores += 1
    finally:
        connection.close()

    print(f"Inserted {inserted_snapshots} climate_snapshots rows (months not already present)")
    print(f"Inserted {inserted_scores} risk_scores rows (computed by the index)\n")

    latest = panel.sort_values("date").groupby("region_id").tail(1)
    print("Latest computed risk score per monitored region:")
    for row in latest.itertuples():
        print(
            f"  {row.region_id:34s} {row.year}-{row.month:02d}  "
            f"score {row.risk_score:5.1f}  level {row.risk_level}  "
            f"(drought {row.drought_index:4.0f}  flood {row.flood_exposure:4.0f}  heat {row.heat_stress:4.0f})"
        )


if __name__ == "__main__":
    main()
