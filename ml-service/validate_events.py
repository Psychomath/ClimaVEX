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

# Permutations behind the skill test below. 10,000 puts the resolution of the
# p-value at 1e-4, which is finer than anything this sample size can support.
PERMUTATIONS = 10_000
SKILL_SEED = 42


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


def skill_test(panel, checks: list[tuple[str, str, int]], observed_hits: int) -> dict:
    """Is the hit rate better than drawing the same number of region-months at
    random? Answered by permutation rather than asserted.

    WHY THE OBVIOUS NULL IS NOT GOOD ENOUGH. The headline "chance level is 15%"
    is true only for a month drawn uniformly from a region's record. But these
    events are not uniformly distributed: every heat_stress event here falls in
    June-August, and heat stress is seasonally high every summer. An index that
    did nothing but track the calendar would clear a uniform null easily and
    look skilful. So two nulls are run:

      UNCONDITIONAL  months drawn at random from the region's whole record.
                     Beating this only shows the flagged months are unusual.
      SEASON-MATCHED months drawn from the SAME calendar month in other years.
                     This asks the question that matters -- was August 2021
                     extreme *for an August* -- and is the one to read.

    A hit rate that clears the unconditional null but not the season-matched one
    means the index is recognising summer, not recognising the event.
    """
    rng = np.random.default_rng(SKILL_SEED)
    n = len(checks)
    if n == 0:
        return {}

    # Precompute each region's hazard history once; the permutation loop is
    # otherwise dominated by re-slicing the panel.
    histories: dict[tuple[str, str], np.ndarray] = {}
    by_month: dict[tuple[str, str, int], np.ndarray] = {}
    for region_id, hazard, month in checks:
        if (region_id, hazard) not in histories:
            rows = panel[panel.region_id == region_id]
            histories[(region_id, hazard)] = rows[hazard].to_numpy()
        if (region_id, hazard, month) not in by_month:
            rows = panel[(panel.region_id == region_id) & (panel.month == month)]
            by_month[(region_id, hazard, month)] = rows[hazard].to_numpy()

    def run(season_matched: bool) -> np.ndarray:
        rates = np.empty(PERMUTATIONS)
        for iteration in range(PERMUTATIONS):
            hits = 0
            for region_id, hazard, month in checks:
                history = histories[(region_id, hazard)]
                pool = by_month[(region_id, hazard, month)] if season_matched else history
                if len(pool) == 0:
                    continue
                value = pool[rng.integers(len(pool))]
                # Scored exactly as a real check is: percentile against the
                # region's full history, so the two are directly comparable.
                if float((history < value).mean() * 100) >= HIT_PERCENTILE:
                    hits += 1
            rates[iteration] = hits / n
        return rates

    observed_rate = observed_hits / n
    out: dict = {"observedHitRate": observed_rate, "checks": n, "permutations": PERMUTATIONS}

    for label, season_matched in (("unconditional", False), ("seasonMatched", True)):
        null_rates = run(season_matched)
        # +1 in numerator and denominator: the observed outcome is itself one
        # possible arrangement, so a p-value can never be exactly zero.
        p_value = float((np.sum(null_rates >= observed_rate) + 1) / (PERMUTATIONS + 1))
        out[label] = {
            "nullMeanHitRate": float(null_rates.mean()),
            "nullP95HitRate": float(np.quantile(null_rates, 0.95)),
            "pValue": p_value,
            "significant": p_value < 0.05,
        }
    return out


def main() -> None:
    panel = build_panel()
    lookup = panel.set_index(["region_id", "year", "month"])

    results, hit_count, checked_count = [], 0, 0
    # (region, hazard, calendar month) for every check actually scored -- the
    # skill test resamples exactly this set, so the null matches the test.
    checks: list[tuple[str, str, int]] = []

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
                checks.append((region_id, event.hazard, month))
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

    print(f"\nSkill test: {PERMUTATIONS:,} permutations of the same {checked_count} region-months")
    skill = skill_test(panel, checks, hit_count)
    for label, title in (
        ("unconditional", "vs random months"),
        ("seasonMatched", "vs the same month in other years"),
    ):
        entry = skill.get(label)
        if not entry:
            continue
        print(
            f"  {title:34s} null {entry['nullMeanHitRate']:.0%} "
            f"(95th pct {entry['nullP95HitRate']:.0%})   p = {entry['pValue']:.4f}"
            f"   {'SIGNIFICANT' if entry['significant'] else 'not significant'}"
        )
    if skill.get("seasonMatched") and not skill["seasonMatched"]["significant"]:
        print("\n  The season-matched test is the one that matters, and it does not clear 0.05.")
        print("  On this evidence the index is not shown to distinguish an event month from")
        print("  an ordinary month of the same season. Read the hit rate accordingly.")

    report = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "hitPercentileThreshold": HIT_PERCENTILE,
        "chanceLevel": (100 - HIT_PERCENTILE) / 100,
        "overallHitRate": overall,
        "totalHits": hit_count,
        "totalChecked": checked_count,
        "skill": skill,
        "caveats": [
            "The raw hit rate is measured against a uniform null, which a purely seasonal "
            "index would beat without any event skill. The season-matched permutation test "
            "under `skill` is the one that controls for that.",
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
