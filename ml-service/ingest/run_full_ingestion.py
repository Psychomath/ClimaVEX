"""The single entry point for a full ingestion cycle: Sentinel-2 (NDVI) +
ERA5 (weather) for the most recent COMPLETE calendar month, merged into one
combined, validated ClimateSnapshot row per region, then scored by the climate
risk index. This is what Airflow schedules weekly (see
airflow/dags/climavex_ingestion_dag.py).

WHY A COMPLETE MONTH, AND WHY MONTHLY MEANS (changed 2026-08-18). This job used
to request the last ~7 days from ERA5's hourly product and sample four
timestamps a day. Scoring those readings produced obvious nonsense -- three of
six regions at risk level 5 at once, Antalya at 99.3 -- and the cause was not
the data but the comparison. The risk index scores an observation against that
region's climatology for the calendar month, and those climatologies are built
from ERA5 MONTHLY MEANS. Feeding it a partial month compares unlike with
unlike: the first half of August is reliably hotter than the August average
around the Mediterranean, so a mid-month reading looked like a +3 sigma heat
anomaly when it was simply a normal early August.

That is a training/serving skew, the classic kind: both halves were correct on
their own and only wrong together. The fix is to make the live path aggregate
exactly the way the historical path does -- same ERA5 product, same calendar
month boundaries, same NDVI aggregation interval -- so a live score and a
backfilled score for the same month are computed identically and are directly
comparable.

The cost is that "live" means the last complete month rather than the last
week. That is the honest resolution for a monthly index, and it costs less than
it sounds: ERA5 publishes with roughly five days of latency, so sub-monthly
real-time scoring was never actually on the table.

Run manually: ml-service/.venv/Scripts/python.exe -m ingest.run_full_ingestion
"""

from __future__ import annotations

import calendar
import sys
from datetime import date, datetime, timedelta, timezone

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from dotenv import load_dotenv

load_dotenv("../.env")

from .era5 import get_client, request_region_monthly_means  # noqa: E402
from .parse_era5 import parse_era5_monthly_means  # noqa: E402
from .regions import REGIONS  # noqa: E402
from .score_snapshot import score_latest_snapshots  # noqa: E402
from .sentinel2 import get_access_token, get_ndvi_history  # noqa: E402
from .soil_properties import load_soil_profiles, wilting_point_and_field_capacity  # noqa: E402
from .write_snapshot import write_partial_updates  # noqa: E402


def last_complete_month(today: date | None = None) -> tuple[int, int]:
    first_of_this_month = (today or date.today()).replace(day=1)
    previous_month_end = first_of_this_month - timedelta(days=1)
    return previous_month_end.year, previous_month_end.month


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """Returns (first of the month, first of the NEXT month).

    The end is deliberately the following month's first day rather than this
    month's last. A P1M aggregation bucket starting on the 1st runs to the 1st
    of the next month, so a range ending on the 31st cannot contain it and the
    Statistical API returns zero buckets -- with HTTP 200 and status "OK", not
    an error. That silently produced "0/6 regions succeeded" and made a live
    month look like missing satellite coverage when the data was there.
    """
    _ = calendar  # month length is not needed once the end is exclusive
    next_month = date(year + (month == 12), (month % 12) + 1, 1)
    return date(year, month, 1), next_month


def fetch_ndvi(year: int, month: int) -> dict[str, dict]:
    """One Statistical API call per region over the target month, at the same
    P1M aggregation the historical backfill uses."""
    token = get_access_token()
    start, end = month_bounds(year, month)
    updates: dict[str, dict] = {}

    for region in REGIONS:
        try:
            response = get_ndvi_history(region, token, start, end, interval="P1M")
        except Exception as exc:  # noqa: BLE001 — one bad region shouldn't fail the cycle
            print(f"  WARNING: {region.name}: {exc}")
            continue

        for bucket in response.get("data", []):
            outputs = bucket.get("outputs")
            if not outputs:
                continue
            stats = outputs["default"]["bands"]["B0"]["stats"]
            if stats.get("sampleCount", 0) == stats.get("noDataCount", 0):
                continue
            updates[region.id] = {"vegetationIndex": round(float(stats["mean"]), 4)}
            break

    return updates


def fetch_weather(year: int, month: int) -> dict[str, dict]:
    client = get_client()
    # Same per-region wilting-point/field-capacity as the historical backfill
    # (ingest.soil_properties) -- using the flat fallback here while the
    # backfill uses real soil texture would be exactly the training/serving
    # skew this module's docstring already warns about for the aggregation
    # window, just on a different axis (normalization instead of period).
    soil_profiles = load_soil_profiles()
    updates: dict[str, dict] = {}

    for region in REGIONS:
        wilting_point, field_capacity = wilting_point_and_field_capacity(region.id, soil_profiles)
        try:
            path = request_region_monthly_means(client, region, [str(year)], [f"{month:02d}"])
            records = parse_era5_monthly_means(path, wilting_point, field_capacity)
        except Exception as exc:  # noqa: BLE001
            print(f"  WARNING: {region.name}: {exc}")
            continue

        match = next((r for r in records if r["year"] == year and r["month"] == month), None)
        if match:
            updates[region.id] = {
                "temperatureC": match["temperatureC"],
                "rainfallMm": match["rainfallMm"],
                "soilMoisturePct": match["soilMoisturePct"],
            }

    return updates


def merge(*update_dicts: dict[str, dict]) -> dict[str, dict]:
    merged: dict[str, dict] = {}
    for updates in update_dicts:
        for region_id, fields in updates.items():
            merged.setdefault(region_id, {}).update(fields)
    return merged


def main() -> None:
    year, month = last_complete_month()
    print(f"=== ClimaVex full ingestion cycle — {year}-{month:02d} (last complete month) ===")

    print("\n[1/4] Sentinel-2 NDVI...")
    ndvi_updates = fetch_ndvi(year, month)
    print(f"  {len(ndvi_updates)}/{len(REGIONS)} regions succeeded")

    print("\n[2/4] ERA5 monthly means...")
    weather_updates = fetch_weather(year, month)
    print(f"  {len(weather_updates)}/{len(REGIONS)} regions succeeded")

    print("\n[3/4] Merging and writing combined snapshots to Postgres...")
    combined = merge(ndvi_updates, weather_updates)
    # Dated mid-month to match the backfilled historical rows, so live and
    # historical readings interleave by the month they describe rather than by
    # the day the job happened to run.
    recorded_at = datetime(year, month, 15, 12, 0, tzinfo=timezone.utc)
    written = write_partial_updates(combined, recorded_at=recorded_at)
    print(f"  Wrote combined snapshots for: {written}")

    missing = [region.id for region in REGIONS if region.id not in written]
    if missing:
        print(f"  Regions with no data written this cycle: {missing}")

    # Scoring runs in the same cycle as ingestion on purpose: a snapshot with no
    # score leaves the dashboard showing fresh measurements beside a stale risk
    # number, which is exactly the state this project was in before.
    print("\n[4/4] Scoring the new snapshots with the climate-risk index...")
    for region_id, score, level in score_latest_snapshots():
        print(f"  {region_id:34s} score {score:5.1f}  level {level}")

    print("\n=== Ingestion cycle complete ===")


if __name__ == "__main__":
    main()
