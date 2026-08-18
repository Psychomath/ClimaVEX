"""Backtests the risk index against climate events that actually happened.

Every metric elsewhere in Phase 4 is internal: the index is scored against
itself, or a model is scored against a held-out slice of the same data. None of
that tells you whether the index responds to real drought and real floods. This
does, by naming events that are independently documented -- Turkey's 2020-21
drought, the August 2021 Black Sea floods, the March 2023 Sanliurfa floods, the
2023 and 2024 heat waves -- and asking whether the affected region-months stand
out in the index we compute from satellite and reanalysis data.

HOW A HIT IS SCORED. Each event names the regions it hit, the months it hit
them, and which hazard should respond. The check is a PERCENTILE within that
region's own history: if August 2021 rainfall in Ordu is in the top 10% of all
Ordu months, the index caught it. Comparing against the region's own record is
the only fair test -- 200mm is unremarkable in Rize and unheard of in Konya.

WHAT THIS CAN AND CANNOT SHOW, up front:

  - The monitored regions are 18 points, not a map of Turkey. Several real
    events hit provinces we don't sample (the 2021 floods centred on Kastamonu
    and Bartin; the nearest monitored regions are Ordu and Samsun, 200-400km
    east). Those are scored against the nearest region and flagged as
    approximate, because a miss there is a coverage limitation, not an index
    failure.
  - ERA5 monthly means smooth away single-day extremes. A flash flood that
    dropped its rain in six hours can leave a monthly total that looks normal.
    Monthly data cannot detect sub-monthly events, and no amount of index
    tuning changes that.
  - This is a check for RESPONSIVENESS, not a validated loss model. Confirming
    the index moves during real droughts is necessary before trusting it; it
    is nowhere near sufficient to price insurance on.

Run: ml-service/.venv/Scripts/python.exe validate_events.py
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

from dataset import ARTIFACTS_DIR, build_panel

# Percentile within a region's own history at which we call the index
# responsive. 85 is a judgement call, stated rather than buried: it means the
# month ranks in the most extreme ~1-in-7 for that region, which is roughly
# what "a notable month" should mean over an 8.5-year record.
HIT_PERCENTILE = 85.0


@dataclass(frozen=True)
class ClimateEvent:
    name: str
    regions: list[str]
    months: list[tuple[int, int]]
    hazard: str  # column in the panel that should be elevated
    description: str
    approximate_location: bool = False
    sources: list[str] = field(default_factory=list)


# Events are documented Turkish climate events within the 2018-2026 data
# window. Dates and locations are from contemporaneous reporting and official
# meteorological summaries; they are stated here as the event record this
# backtest is scored against, and should be checked if they are ever used for
# anything beyond this internal sanity check.
EVENTS: list[ClimateEvent] = [
    ClimateEvent(
        name="2020-21 Central Anatolian drought",
        regions=["konya-wheat-district", "karaman-mustafa-demir-wheat", "central-anatolia-mixed-portfolio"],
        months=[(2020, 10), (2020, 11), (2020, 12), (2021, 1), (2021, 2)],
        hazard="drought_index",
        description=(
            "Turkey's driest year in decades. The Konya closed basin was worst affected; "
            "reservoir levels and groundwater fell sharply and Lake Tuz retreated severely."
        ),
    ),
    ClimateEvent(
        name="Summer 2021 drought and heat (Mediterranean)",
        regions=["antalya-greenhouse-region", "izmir-olive-farms", "manisa-vineyards"],
        months=[(2021, 7), (2021, 8)],
        hazard="heat_stress",
        description=(
            "Extreme heat and desiccation across southwestern Turkey, the conditions "
            "underlying the late-July 2021 Manavgat wildfires."
        ),
    ),
    ClimateEvent(
        name="August 2021 Black Sea floods",
        regions=["ordu-hazelnut-belt", "samsun-carsamba-plain"],
        months=[(2021, 8)],
        hazard="flood_exposure",
        description=(
            "Catastrophic flooding across the western Black Sea coast. The centre was "
            "Kastamonu/Sinop/Bartin, which this portfolio does not monitor."
        ),
        approximate_location=True,
    ),
    ClimateEvent(
        name="March 2023 Sanliurfa floods",
        regions=["sanliurfa-cotton-zone", "diyarbakir-wheat-plain"],
        months=[(2023, 3)],
        hazard="flood_exposure",
        description=(
            "Severe flooding in Sanliurfa and Adiyaman weeks after the February 2023 "
            "earthquakes, inundating farmland across the GAP region."
        ),
    ),
    ClimateEvent(
        name="August 2023 heat wave",
        regions=["sanliurfa-cotton-zone", "adana-cukurova-delta", "diyarbakir-wheat-plain"],
        months=[(2023, 8)],
        hazard="heat_stress",
        description="Record-breaking temperatures across southeastern Turkey.",
    ),
    ClimateEvent(
        name="2024 record heat",
        regions=["sanliurfa-cotton-zone", "konya-wheat-district", "adana-cukurova-delta"],
        months=[(2024, 6), (2024, 7), (2024, 8)],
        hazard="heat_stress",
        description="Turkey's warmest year on record, with a severe and prolonged summer heat anomaly.",
    ),
]


def main() -> None:
    panel = build_panel()
    lookup = panel.set_index(["region_id", "year", "month"])

    results, hit_count, checked_count = [], 0, 0

    print(f"Backtesting the risk index against {len(EVENTS)} documented events")
    print(f"A 'hit' means the hazard ranked at or above the {HIT_PERCENTILE:.0f}th percentile")
    print("of that region's own 2018-2026 history.\n")

    for event in EVENTS:
        print("=" * 78)
        print(f"{event.name}   [{event.hazard}]")
        print(f"  {event.description}")
        if event.approximate_location:
            print("  NOTE: nearest monitored regions only -- the event centre is not sampled.")

        event_hits, event_checks, detail = 0, 0, []
        for region_id in event.regions:
            region_history = panel[panel.region_id == region_id][event.hazard]
            if region_history.empty:
                continue

            for year, month in event.months:
                try:
                    value = float(lookup.loc[(region_id, year, month), event.hazard])
                except KeyError:
                    # No satellite pass that month -> the row doesn't exist.
                    # Recorded as a gap rather than silently counted as a miss.
                    detail.append({"region": region_id, "year": year, "month": month, "status": "no-data"})
                    continue

                percentile = float((region_history < value).mean() * 100)
                is_hit = percentile >= HIT_PERCENTILE
                event_checks += 1
                event_hits += int(is_hit)
                detail.append(
                    {
                        "region": region_id,
                        "year": year,
                        "month": month,
                        "value": round(value, 1),
                        "percentile": round(percentile, 1),
                        "hit": is_hit,
                        "status": "hit" if is_hit else "miss",
                    }
                )
                print(
                    f"    {'HIT ' if is_hit else 'miss'}  {region_id:34s} {year}-{month:02d}  "
                    f"{event.hazard}={value:5.1f}  p{percentile:5.1f}"
                )

        rate = event_hits / event_checks if event_checks else 0.0
        print(f"  -> {event_hits}/{event_checks} region-months flagged ({rate:.0%})")
        hit_count += event_hits
        checked_count += event_checks
        results.append(
            {
                "name": event.name,
                "hazard": event.hazard,
                "description": event.description,
                "approximateLocation": event.approximate_location,
                "hits": event_hits,
                "checked": event_checks,
                "hitRate": rate,
                "detail": detail,
            }
        )

    overall = hit_count / checked_count if checked_count else 0.0
    print("\n" + "=" * 78)
    print(f"OVERALL: {hit_count}/{checked_count} event region-months flagged ({overall:.0%})")
    print(
        f"Chance level is {100 - HIT_PERCENTILE:.0f}% -- that is what a random month would score, "
        "and the number this has to beat to mean anything."
    )

    report = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "hitPercentileThreshold": HIT_PERCENTILE,
        "chanceLevel": (100 - HIT_PERCENTILE) / 100,
        "overallHitRate": overall,
        "totalHits": hit_count,
        "totalChecked": checked_count,
        "caveats": [
            "18 sampled regions are points, not national coverage; some documented events "
            "are scored against the nearest monitored region and marked approximate.",
            "ERA5 monthly means cannot represent sub-monthly extremes such as flash floods.",
            "This tests whether the index responds to real events. It is not a validated "
            "loss model and does not support financial pricing on its own.",
        ],
        "events": results,
    }
    (ARTIFACTS_DIR / "event-validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nWrote {ARTIFACTS_DIR / 'event-validation.json'}")


if __name__ == "__main__":
    main()
