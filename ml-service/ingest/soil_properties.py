"""Per-region wilting point and field capacity from real soil texture, replacing
the flat WILTING_POINT_M3M3=0.10 / FIELD_CAPACITY_M3M3=0.40 constants that
`parse_era5.py` used for every region regardless of soil type.

WHY THIS MATTERS MORE THAN IT LOOKS. `soil_moisture_pct` is not only z-scored
before it drives risk (where a per-region affine rescale is close to a no-op,
since a z-score divides out both an offset and a scale). It also feeds
`add_structural_exposure` as a raw percentile RANK across all 18 regions x 12
months, and that IS sensitive to the rescale: a sandy soil that reads "50%
full" and a clay soil that reads "50% full" hold very different amounts of
water actually available to a plant's roots, because they have different
field capacities and wilting points. Ranking them on the same flat 0.10-0.40
scale silently assumes they don't, which is a real error, not a rounding one --
structural_exposure carries 40% of the risk-score weight.

SOURCE: SoilGrids v2.0 (ISRIC — World Soil Information), a public REST API,
no authentication required: https://rest.isric.org/soilgrids/v2.0/properties.
250m resolution, global coverage. Properties pulled: sand%, clay%, soil
organic carbon (SOC), at 0-5cm and 5-15cm depth.

DEPTH WEIGHTING. ERA5's `swvl1` (what parse_era5.py reads) is volumetric soil
water in ECMWF's soil layer 1, defined as 0-7cm. SoilGrids' layers are 0-5cm
and 5-15cm, which don't line up with that boundary. Weighted 5:2 -- the 0-5cm
layer contributes fully (5 of the 7cm), the 5-15cm layer contributes its share
of the remaining 2cm -- rather than picking one layer and ignoring the seam.

PEDOTRANSFER FUNCTION: Saxton & Rawls (2006), "Soil Water Characteristic
Estimates by Texture and Organic Matter for Hydrologic Solutions" (Soil
Science Society of America Journal 70:1569-1578) -- a standard, widely-cited
regression from texture to the water content at wilting point (-1500 kPa) and
field capacity (-33 kPa). This is published soil science, not a fitted or
invented model. Organic matter (OM%) is approximated from organic carbon (OC%)
via OM = OC * 1.724 (the van Bemmelen factor), the conventional conversion
when only OC is measured.

Run: ml-service/.venv/Scripts/python.exe -m ingest.soil_properties
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
import time
from pathlib import Path

import requests

from ingest.regions import TRAINING_REGIONS, Region

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"
OUTPUT_PATH = ARTIFACTS_DIR / "soil_profiles.json"

SOILGRIDS_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
DEPTHS = ["0-5cm", "5-15cm"]
DEPTH_WEIGHTS = {"0-5cm": 5.0, "5-15cm": 2.0}  # of ERA5 swvl1's 0-7cm, see module docstring
PROPERTIES = ["sand", "clay", "soc"]

# Fallback if SoilGrids is unreachable for a region (rate limit, outage, or a
# coordinate the service has no coverage for) -- the flat constant this whole
# module exists to replace. A region falling back is loud in the output, not
# silent, so it's never mistaken for a real per-region estimate.
FALLBACK_WILTING_POINT_M3M3 = 0.10
FALLBACK_FIELD_CAPACITY_M3M3 = 0.40

VAN_BEMMELEN_FACTOR = 1.724  # organic carbon % -> organic matter %, conventional approximation
REQUEST_TIMEOUT_S = 45
RETRIES = 3

# Real finding, not a guess: 6 concurrent requests to ISRIC's API produced an
# HTTPError on every single one of them, while single sequential requests (the
# probe this module was built on) succeeded cleanly and fast. Whatever ISRIC's
# server-side limit is, it reacts badly to a burst -- so this fetches serially
# with a small courtesy delay, at the cost of ~18 * (~1-2s) wall time instead
# of the several-times-faster concurrent version that doesn't actually work
# against this particular API.
REQUEST_GAP_S = 0.5


# (lon_offset, lat_offset) pairs tried, in order, when the primary coordinate
# comes back an HTTP 200 full of `null` values. Real finding (2026-08-19), not
# a guess: after the 503 outage documented above, 16 of 18 regions' EXACT
# stored coordinates kept returning null long after the outage itself
# cleared, while a point moved on a SINGLE axis by as little as 0.01 degrees
# (~1 km) returned real data immediately and consistently on retry -- for
# Karaman specifically, +lon alone recovered it. That is a poisoned cache
# entry keyed on the precise coordinate that got hammered during the outage,
# not a real data gap: SoilGrids is 250m-resolution global coverage, and soil
# texture does not go from "present" to "absent" over a few hundred metres.
#
# Cardinal offsets are tried before diagonals because the Karaman case showed
# the null tile can be narrow on one axis and clear on the other -- a
# diagonal-only search moves both axes at once and can miss a fix a
# single-axis nudge would have found.
#
# Not every null is this artifact, though -- Antalya (a coastal/urban
# greenhouse region) stayed null out to 0.05 degrees (~5.5 km) inland in every
# direction tested, which looks like a genuinely sparser/missing coverage
# area rather than one poisoned tile. The search below is bounded and falls
# back to the flat constant rather than searching indefinitely for regions
# like that.
NULL_RETRY_OFFSETS_DEG = [
    (0.0, 0.0),
    (0.01, 0.0), (-0.01, 0.0), (0.0, 0.01), (0.0, -0.01),
    (0.02, 0.0), (-0.02, 0.0), (0.0, 0.02), (0.0, -0.02),
    (0.02, 0.02), (-0.02, -0.02), (0.02, -0.02), (-0.02, 0.02),
]


def _query_point(lon: float, lat: float) -> dict | None:
    """One SoilGrids request at an exact point. Returns the parsed JSON, or
    None if the request failed outright after retrying (network/HTTP error,
    as opposed to a 200 full of nulls, which the caller handles separately).
    """
    for attempt in range(RETRIES):
        try:
            response = requests.get(
                SOILGRIDS_URL,
                params={"lon": lon, "lat": lat, "property": PROPERTIES, "depth": DEPTHS, "value": "mean"},
                timeout=REQUEST_TIMEOUT_S,
            )
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            if attempt == RETRIES - 1:
                detail = ""
                error_response = getattr(exc, "response", None)
                if error_response is not None:
                    detail = f" [HTTP {error_response.status_code}: {error_response.text[:200]!r}]"
                print(f"    ({lon:.4f}, {lat:.4f}): unreachable ({type(exc).__name__}){detail}", flush=True)
                return None
            time.sleep(2**attempt)
    return None


def _extract_texture(payload: dict) -> dict[str, float] | None:
    """Depth-weighted sand/clay/OC from one SoilGrids response, or None if any
    property is missing a depth (a real gap, or the null-tile symptom above)."""
    by_property: dict[str, dict[str, float]] = {}
    for layer in payload["properties"]["layers"]:
        d_factor = layer["unit_measure"]["d_factor"]
        by_depth = {}
        for depth in layer["depths"]:
            raw = depth["values"]["mean"]
            if raw is None:
                continue
            by_depth[depth["label"]] = raw / d_factor
        by_property[layer["name"]] = by_depth

    def depth_weighted(prop: str) -> float | None:
        values = by_property.get(prop, {})
        if not all(d in values for d in DEPTHS):
            return None
        total_weight = sum(DEPTH_WEIGHTS.values())
        return sum(values[d] * DEPTH_WEIGHTS[d] for d in DEPTHS) / total_weight

    sand_pct = depth_weighted("sand")
    clay_pct = depth_weighted("clay")
    soc_gkg = depth_weighted("soc")  # target_units is g/kg; g/kg -> % by weight is /10.
    if sand_pct is None or clay_pct is None or soc_gkg is None:
        return None
    return {"sand_pct": sand_pct, "clay_pct": clay_pct, "oc_pct": soc_gkg / 10.0}


def fetch_texture(region: Region) -> dict[str, float] | None:
    """Sand%, clay%, organic-matter% near the region's coordinates, depth-
    weighted to ERA5 swvl1's 0-7cm layer. Tries the exact point first, then a
    handful of small nearby offsets if the exact point comes back a `null`
    tile (see NULL_RETRY_OFFSETS_DEG). Returns None only if every offset either
    fails outright or is also null -- the caller falls back to the flat
    constant rather than crashing an 18-region batch over one bad coordinate.
    """
    for lon_offset, lat_offset in NULL_RETRY_OFFSETS_DEG:
        lon, lat = region.lng + lon_offset, region.lat + lat_offset
        payload = _query_point(lon, lat)
        if payload is None:
            continue  # request itself failed; try the next offset anyway
        texture = _extract_texture(payload)
        if texture is not None:
            if (lon_offset, lat_offset) != (0.0, 0.0):
                print(
                    f"  {region.name}: exact point was a null tile, recovered at "
                    f"({lon_offset:+.2f}, {lat_offset:+.2f}) deg",
                    flush=True,
                )
            return texture

    print(f"  {region.name}: SoilGrids returned no usable data at any offset -- falling back", flush=True)
    return None


def saxton_rawls_wp_fc(sand_pct: float, clay_pct: float, oc_pct: float) -> tuple[float, float]:
    """Saxton & Rawls (2006) equations 1-4: texture -> volumetric water content
    (m3/m3) at wilting point (theta_1500, -1500 kPa) and field capacity
    (theta_33, -33 kPa). S and C are sand/clay as FRACTIONS (0-1); OM is
    organic matter as a PERCENT (not a fraction) -- getting that mismatched
    would silently produce a wrong-magnitude result, so it's called out here
    rather than left implicit in the arithmetic.
    """
    s = sand_pct / 100.0
    c = clay_pct / 100.0
    om = oc_pct * VAN_BEMMELEN_FACTOR

    theta_1500t = -0.024 * s + 0.487 * c + 0.006 * om + 0.005 * (s * om) - 0.013 * (c * om) + 0.068 * (s * c) + 0.031
    theta_1500 = theta_1500t + (0.14 * theta_1500t - 0.02)

    theta_33t = -0.251 * s + 0.195 * c + 0.011 * om + 0.006 * (s * om) - 0.027 * (c * om) + 0.452 * (s * c) + 0.299
    theta_33 = theta_33t + (1.283 * theta_33t**2 - 0.374 * theta_33t - 0.015)

    # Physical bounds: a wilting point above field capacity, or either outside
    # [0, 0.6] m3/m3, would mean the texture inputs or the PTF broke down for
    # this coordinate (e.g. a rock outcrop or a data gap) rather than that the
    # soil is genuinely unusual. Falling back for that one region beats
    # feeding a nonsensical normalization constant into the whole pipeline.
    if not (0.0 < theta_1500 < theta_33 < 0.6):
        raise ValueError(f"implausible PTF output: WP={theta_1500:.3f}, FC={theta_33:.3f}")

    return round(theta_1500, 4), round(theta_33, 4)


def _profile_one(region: Region) -> tuple[str, dict]:
    texture = fetch_texture(region)
    if texture is not None:
        try:
            wilting_point, field_capacity = saxton_rawls_wp_fc(**texture)
            print(
                f"  {region.name:38s} sand={texture['sand_pct']:.0f}% clay={texture['clay_pct']:.0f}% "
                f"OC={texture['oc_pct']:.1f}%  ->  WP={wilting_point:.3f} FC={field_capacity:.3f}",
                flush=True,
            )
            return region.id, {
                "source": "soilgrids-saxton-rawls",
                "sandPct": round(texture["sand_pct"], 1),
                "clayPct": round(texture["clay_pct"], 1),
                "organicCarbonPct": round(texture["oc_pct"], 2),
                "wiltingPointM3m3": wilting_point,
                "fieldCapacityM3m3": field_capacity,
            }
        except ValueError as exc:
            print(f"  {region.name}: {exc} -- falling back", flush=True)

    return region.id, {
        "source": "fallback-flat-constant",
        "wiltingPointM3m3": FALLBACK_WILTING_POINT_M3M3,
        "fieldCapacityM3m3": FALLBACK_FIELD_CAPACITY_M3M3,
    }


def build_soil_profiles() -> dict[str, dict]:
    results = []
    for i, region in enumerate(TRAINING_REGIONS):
        if i > 0:
            time.sleep(REQUEST_GAP_S)
        results.append(_profile_one(region))
    return dict(results)


def load_soil_profiles() -> dict[str, dict]:
    if not OUTPUT_PATH.exists():
        raise FileNotFoundError(f"{OUTPUT_PATH} not found -- run `python -m ingest.soil_properties` first.")
    return json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))


# DISABLED 2026-09-28 -- a real bug, not a tuning choice. Saxton-Rawls wilting
# points from a 250m SoilGrids point (0.19-0.28 m3/m3 here) are on a different
# scale from ERA5's swvl1, which is H-TESSEL model state over a ~31km cell with
# ECMWF's OWN soil texture. Pairing them clamped 43% of all region-months to
# exactly 0% soil moisture (7% under the flat constant) -- Ordu and Samsun, the
# wettest regions in the set, read 0% in every one of 103 months -- and
# produced test-year anomalies up to 19.9 sigma against a training max of 2.4.
# The "+0.437" skill the change reported came from the persistence baseline
# degrading faster than the model did (correlation fell 0.30 -> 0.19).
# A consistent per-region scale needs ERA5's own soil type (`slt`) and
# H-TESSEL's per-texture parameters, not an external texture map. Until then
# every region uses the flat constant, the last validated behaviour. The
# fetched profiles stay in soil_profiles.json as real data for that follow-up.
USE_SOILGRIDS_PROFILES = False


def wilting_point_and_field_capacity(region_id: str, profiles: dict[str, dict] | None = None) -> tuple[float, float]:
    """Convenience lookup for callers that just want the two numbers."""
    if not USE_SOILGRIDS_PROFILES:
        return FALLBACK_WILTING_POINT_M3M3, FALLBACK_FIELD_CAPACITY_M3M3
    profiles = profiles if profiles is not None else load_soil_profiles()
    entry = profiles.get(region_id)
    if entry is None:
        return FALLBACK_WILTING_POINT_M3M3, FALLBACK_FIELD_CAPACITY_M3M3
    return entry["wiltingPointM3m3"], entry["fieldCapacityM3m3"]


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Fetching soil texture for {len(TRAINING_REGIONS)} regions from SoilGrids v2.0...\n")
    profiles = build_soil_profiles()
    fallbacks = [rid for rid, p in profiles.items() if p["source"] == "fallback-flat-constant"]
    OUTPUT_PATH.write_text(json.dumps(profiles, indent=2), encoding="utf-8")
    print(f"\nWrote {OUTPUT_PATH}")
    if fallbacks:
        print(f"WARNING: {len(fallbacks)} region(s) fell back to the flat constant: {fallbacks}")


if __name__ == "__main__":
    main()
