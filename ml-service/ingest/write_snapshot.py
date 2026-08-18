"""Writes real ingestion results into Postgres as new ClimateSnapshot rows.

Design: ClimateSnapshot is already a time-series in the Prisma schema (one
row per region per reading, ordered by recordedAt) — built for exactly this,
so real ingestion just means inserting a new row per region rather than
overwriting anything. Fields we don't have a real source for yet are carried
forward from the previous snapshot rather than left null, so partial
ingestion runs (e.g. Sentinel-2 landed, ERA5 still pending license
acceptance) don't wipe out otherwise-good seeded values.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

import psycopg2
import psycopg2.extras

from .regions import REGIONS
from .validate import validate_snapshot_values


def get_connection():
    # Prisma's DATABASE_URL includes ?schema=public, which psycopg2 doesn't
    # understand as a DSN param (it's Prisma-specific) — strip it. "public"
    # is Postgres's default schema anyway, so no search_path override needed.
    dsn = os.environ["DATABASE_URL"].split("?")[0]
    return psycopg2.connect(dsn)


def latest_snapshot(cur, region_id: str) -> dict | None:
    cur.execute(
        """
        SELECT "rainfallMm", "temperatureC", "soilMoisturePct", "vegetationIndex",
               "droughtIndex", "floodExposure"
        FROM climate_snapshots
        WHERE "regionId" = %s
        ORDER BY "recordedAt" DESC
        LIMIT 1
        """,
        (region_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    cols = ["rainfallMm", "temperatureC", "soilMoisturePct", "vegetationIndex", "droughtIndex", "floodExposure"]
    return dict(zip(cols, row))


def insert_snapshot(cur, region_id: str, values: dict, recorded_at: datetime | None = None) -> None:
    # recorded_at defaults to now(), but callers ingesting a specific calendar
    # month pass that month's date instead, so the row is timestamped by the
    # period it describes rather than by when the job ran.
    recorded_at = recorded_at or datetime.now(timezone.utc)
    cur.execute(
        """
        INSERT INTO climate_snapshots
            (id, "regionId", "rainfallMm", "temperatureC", "soilMoisturePct",
             "vegetationIndex", "droughtIndex", "floodExposure", "recordedAt")
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
            "rainfallMm" = EXCLUDED."rainfallMm", "temperatureC" = EXCLUDED."temperatureC",
            "soilMoisturePct" = EXCLUDED."soilMoisturePct",
            "vegetationIndex" = EXCLUDED."vegetationIndex",
            "droughtIndex" = EXCLUDED."droughtIndex",
            "floodExposure" = EXCLUDED."floodExposure"
        """,
        (
            f"real-{region_id}-{recorded_at:%Y-%m}",
            region_id,
            values["rainfallMm"],
            values["temperatureC"],
            values["soilMoisturePct"],
            values["vegetationIndex"],
            values["droughtIndex"],
            values["floodExposure"],
            recorded_at,
        ),
    )


DEFAULT_SNAPSHOT = {
    "rainfallMm": 0,
    "temperatureC": 0,
    "soilMoisturePct": 0,
    "vegetationIndex": 0,
    "droughtIndex": 0,
    "floodExposure": 0,
}


def write_partial_updates(field_updates: dict[str, dict], recorded_at: datetime | None = None) -> list[str]:
    """field_updates: {region_id: {field_name: value, ...}} — only the fields
    a given ingestion run actually has real values for. Everything else is
    carried forward from that region's previous snapshot. Values are
    validated (plausible-range clamped) before insert. One combined row is
    written per region per call — callers that have multiple sources for the
    same ingestion cycle (e.g. Sentinel-2 + ERA5) should merge them into one
    field_updates dict and call this once, not once per source, so a
    region's readings from the same time window land in one coherent
    snapshot row rather than several partial ones (temporal alignment).
    Returns the list of region ids successfully written."""
    written = []
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                for region in REGIONS:
                    updates = field_updates.get(region.id)
                    if not updates:
                        continue
                    previous = latest_snapshot(cur, region.id) or DEFAULT_SNAPSHOT
                    values = validate_snapshot_values(region.id, {**previous, **updates})
                    insert_snapshot(cur, region.id, values, recorded_at)
                    written.append(region.id)
    finally:
        conn.close()
    return written


def build_ndvi_updates(ndvi_results: dict[str, dict]) -> dict[str, dict]:
    """ndvi_results: {region_id: Statistical API response dict}. Pure
    dict-builder (no DB write) so callers can merge with other sources
    before writing — see write_partial_updates' docstring on temporal
    alignment."""
    updates = {}
    for region_id, result in ndvi_results.items():
        if not result or "error" in result:
            continue
        try:
            mean_ndvi = result["data"][0]["outputs"]["default"]["bands"]["B0"]["stats"]["mean"]
        except (KeyError, IndexError):
            continue
        updates[region_id] = {"vegetationIndex": round(float(mean_ndvi), 4)}
    return updates


def write_ndvi_results(ndvi_results: dict[str, dict]) -> list[str]:
    """Standalone convenience wrapper — writes Sentinel-2 results alone.
    Prefer run_full_ingestion.py for scheduled runs so NDVI and weather land
    in the same combined snapshot row."""
    return write_partial_updates(build_ndvi_updates(ndvi_results))


def write_era5_results(era5_indicators: dict[str, dict]) -> list[str]:
    """Standalone convenience wrapper — writes ERA5 results alone.
    era5_indicators: {region_id: {temperatureC, rainfallMm, soilMoisturePct}}
    as produced by parse_era5.parse_era5_snapshot()."""
    return write_partial_updates(era5_indicators)


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv("../.env")
    from .sentinel2 import ingest_all

    print("Fetching real Sentinel-2 NDVI for all regions...")
    results = ingest_all(days_back=30)
    print("Writing to Postgres...")
    written = write_ndvi_results(results)
    print(f"Wrote new ClimateSnapshot rows (real NDVI) for: {written}")
