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

# Training-only regions (2026-08-18). These are NOT part of the product's 6
# monitored regions -- they never appear in the app, the DB, or the weekly
# ingestion DAG, so adding them costs nothing at ingestion time. They exist
# purely to widen the *climatic* range the risk model is fitted on.
#
# Why this specific list: the 6 product regions are clustered in Turkey's
# semi-arid interior + Mediterranean/Aegean coast, so a model trained only on
# them has never seen a genuinely wet climate. Every region below is a real
# Turkish agricultural area chosen to span the country's actual agro-climatic
# range -- the eastern Black Sea (Rize is the wettest place in Turkey, ~2200mm
# a year, vs. Konya's ~320mm), the cold eastern highlands (Erzurum, Van), the
# irrigated Çukurova delta, and the wetter Thrace/Marmara belt. Without this
# spread, "anomalously wet" is a condition the model could never learn,
# because it isn't present anywhere in the 6 product regions' history.
TRAINING_ONLY_REGIONS: list[Region] = [
    Region("rize-tea-gardens", "Rize Tea Gardens", 41.0201, 40.5234, half_width_deg=0.02),
    Region("ordu-hazelnut-belt", "Ordu Hazelnut Belt", 40.9839, 37.8764, half_width_deg=0.02),
    Region("samsun-carsamba-plain", "Samsun Çarşamba Plain", 41.2000, 36.7250, half_width_deg=0.03),
    Region("adana-cukurova-delta", "Adana Çukurova Delta", 36.9981, 35.3213, half_width_deg=0.03),
    Region("erzurum-highland-pasture", "Erzurum Highland Pasture", 39.9043, 41.2679, half_width_deg=0.03),
    Region("van-eastern-plateau", "Van Eastern Plateau", 38.5012, 43.3800, half_width_deg=0.03),
    Region("aydin-menderes-basin", "Aydın Menderes Basin", 37.8450, 27.8456, half_width_deg=0.03),
    Region("canakkale-thrace-sunflower", "Çanakkale Sunflower Fields", 40.1553, 26.4142, half_width_deg=0.03),
    Region("nevsehir-cappadocia-vine", "Nevşehir Cappadocia Vineyards", 38.6247, 34.7139, half_width_deg=0.03),
    Region("diyarbakir-wheat-plain", "Diyarbakır Wheat Plain", 37.9144, 40.2306, half_width_deg=0.03),
    Region("manisa-vineyards", "Manisa Vineyards", 38.6191, 27.4289, half_width_deg=0.03),
    Region("tekirdag-thrace-grain", "Tekirdağ Thrace Grain Belt", 41.0000, 27.5117, half_width_deg=0.03),
]

# The full set used to build the ML training dataset. Product ingestion
# (run_full_ingestion, the Airflow DAG) still iterates REGIONS only.
TRAINING_REGIONS: list[Region] = REGIONS + TRAINING_ONLY_REGIONS


def bbox(region: Region) -> tuple[float, float, float, float]:
    """Returns (min_lng, min_lat, max_lng, max_lat)."""
    return (
        region.lng - region.half_width_deg,
        region.lat - region.half_width_deg,
        region.lng + region.half_width_deg,
        region.lat + region.half_width_deg,
    )
