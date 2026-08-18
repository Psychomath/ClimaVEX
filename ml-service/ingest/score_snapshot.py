"""Scores the newest ClimateSnapshot for each region and writes a matching
RiskScore row.

Before this existed, weekly ingestion wrote fresh measurements but nothing
scored them, so a region page showed this week's satellite readings next to a
risk score computed weeks earlier. The scores themselves came from
prisma/seed.ts -- the numbers printed in the pitch deck.

Called at the end of run_full_ingestion, so every ingestion cycle produces a
measurement AND the score derived from it, in the same run.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dataset import build_panel, score_observation  # noqa: E402

from .regions import REGIONS  # noqa: E402
from .write_snapshot import get_connection  # noqa: E402


def score_latest_snapshots() -> list[tuple[str, float, int]]:
    """Reads each region's most recent snapshot, scores it, and inserts a
    RiskScore row carrying that snapshot's own timestamp -- not now() -- so the
    score and the reading it came from always line up in the time series.

    Returns (region_id, score, level) for each region scored.
    """
    panel = build_panel()
    scored: list[tuple[str, float, int]] = []

    connection = get_connection()
    try:
        with connection:
            with connection.cursor() as cursor:
                for region in REGIONS:
                    cursor.execute(
                        """
                        SELECT id, "rainfallMm", "temperatureC", "soilMoisturePct",
                               "vegetationIndex", "recordedAt"
                        FROM climate_snapshots
                        WHERE "regionId" = %s
                        ORDER BY "recordedAt" DESC
                        LIMIT 1
                        """,
                        (region.id,),
                    )
                    row = cursor.fetchone()
                    if row is None:
                        continue

                    snapshot_id, rainfall, temperature, soil, vegetation, recorded_at = row
                    try:
                        result = score_observation(
                            region_id=region.id,
                            month=recorded_at.month,
                            rainfall_mm=float(rainfall),
                            temperature_c=float(temperature),
                            soil_moisture_pct=float(soil),
                            vegetation_index=float(vegetation),
                            panel=panel,
                        )
                    except LookupError as exc:
                        print(f"  WARNING: {region.id}: {exc}")
                        continue

                    # Keyed on the snapshot id so re-running a cycle updates
                    # that snapshot's score rather than stacking duplicates.
                    cursor.execute(
                        """
                        INSERT INTO risk_scores
                            (id, "regionId", score, level, drought, flood, soil, "yieldRisk", "recordedAt")
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            score = EXCLUDED.score, level = EXCLUDED.level,
                            drought = EXCLUDED.drought, flood = EXCLUDED.flood,
                            soil = EXCLUDED.soil, "yieldRisk" = EXCLUDED."yieldRisk",
                            "recordedAt" = EXCLUDED."recordedAt"
                        """,
                        (
                            f"live-{snapshot_id}",
                            region.id,
                            int(round(result["riskScore"])),
                            result["riskLevel"],
                            int(round(result["drought"])),
                            int(round(result["flood"])),
                            int(round(result["soil"])),
                            int(round(result["vegetation"])),
                            recorded_at,
                        ),
                    )
                    scored.append((region.id, result["riskScore"], result["riskLevel"]))
    finally:
        connection.close()

    return scored


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

    for region_id, score, level in score_latest_snapshots():
        print(f"  {region_id:34s} score {score:5.1f}  level {level}")
