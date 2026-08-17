"""Plausible-range validation for ingested climate indicators. Every
ingestion writer runs values through this before they reach Postgres —
clamps out-of-range values (sensor/API glitches, unit-conversion mistakes
like the resx/resy and soil-moisture bugs already hit once in this
pipeline) rather than either silently writing garbage or crashing an entire
ingestion run over one bad reading.

Ranges are physical limits (what a value *could* plausibly be), not
statistical bounds — e.g. 45C is a real (if extreme) temperature, so it's
allowed; -50 isn't physically possible in this region and gets clamped.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("climavex.validate")

RANGES = {
    "rainfallMm": (0, 500),  # 500mm in a single ingestion window would be extreme but not impossible
    "temperatureC": (-30, 55),
    "soilMoisturePct": (0, 100),
    "vegetationIndex": (-1, 1),  # NDVI's actual defined range
    "droughtIndex": (0, 100),
    "floodExposure": (0, 100),
}


def validate_snapshot_values(region_id: str, values: dict) -> dict:
    """Clamps each field in `values` to its physical range, logging a
    warning whenever clamping actually changes something (that's a signal
    worth noticing, not just silently swallowing)."""
    cleaned = dict(values)
    for field, value in values.items():
        bounds = RANGES.get(field)
        if bounds is None or value is None:
            continue
        low, high = bounds
        if value < low or value > high:
            logger.warning(
                "%s: %s=%s outside plausible range [%s, %s] — clamping",
                region_id,
                field,
                value,
                low,
                high,
            )
            cleaned[field] = max(low, min(high, value))
    return cleaned
