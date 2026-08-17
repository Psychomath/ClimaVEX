"""The 6 monitored regions (mirrors src/lib/mock-data.ts's REGIONS array).

We don't have real parcel/administrative boundaries for these yet, so each
region is sampled as a small bounding box around its centroid rather than its
true (much larger, for districts/portfolios) extent — a representative
sample, not full-area coverage. That's a deliberate simplification for this
phase: precise boundaries would need real land-parcel data, which isn't one
of the deck's three named sources. Revisit if/when that's sourced.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    id: str
    name: str
    lat: float
    lng: float
    # Half-width of the sample bbox, in degrees. Kept small deliberately to
    # stay cheap on API processing-unit quotas — see module docstring.
    half_width_deg: float = 0.01  # ~1.1km at the equator, less in longitude at these latitudes


REGIONS: list[Region] = [
    Region("karaman-mustafa-demir-wheat", "Mustafa Demir Wheat Farm", 37.1759, 33.2287),
    Region("antalya-greenhouse-region", "Antalya Greenhouse Region", 36.8969, 30.7133),
    Region("izmir-olive-farms", "İzmir Olive Farms", 38.4237, 27.1428),
    Region("konya-wheat-district", "Konya Wheat District", 37.8746, 32.4932, half_width_deg=0.03),
    Region("sanliurfa-cotton-zone", "Şanlıurfa Cotton Zone", 37.1591, 38.7969, half_width_deg=0.03),
    Region("central-anatolia-mixed-portfolio", "Central Anatolia Mixed Portfolio", 39.3, 34.2, half_width_deg=0.05),
]


def bbox(region: Region) -> tuple[float, float, float, float]:
    """Returns (min_lng, min_lat, max_lng, max_lat)."""
    return (
        region.lng - region.half_width_deg,
        region.lat - region.half_width_deg,
        region.lng + region.half_width_deg,
        region.lat + region.half_width_deg,
    )
