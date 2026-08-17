"""Assembles the real historical training dataset from backfilled Sentinel-2
+ ERA5 data (see ingest/sentinel2.py's get_ndvi_history, ingest/era5.py's
request_region_history). This is the teaching/Phase-4-real-data companion to
train.py's generate_synthetic_dataset() — same downstream shape (features +
a risk-level label), but every row here traces back to an actual satellite
pass or weather reanalysis reading, not a random number generator.

Label derivation (feature engineering, explained in-repo since this is the
one genuinely subjective step in the whole pipeline):
  - drought_index = 100 - soil_moisture_pct
        Direct inverse: drier soil -> higher drought risk. Same 0-100 scale
        soil moisture is already on, so no rescaling needed.
  - flood_exposure = clip(rainfall_mm * 12, 0, 100)
        Rough proxy from a single sampled day's rainfall. Weaker signal than
        drought_index -- real flood risk comes from extreme events we're
        likely to miss entirely with one-day-a-month sampling. Known,
        accepted limitation, not hidden.
  - risk score = same weighted formula as train.py's synthetic version,
        now fed real (or real-derived) values instead of jittered archetypes:
        0.38*drought + 0.27*flood + 0.20*(100-soil) + 0.15*(100-ndvi*100) + noise

RETROSPECTIVE FIX (2026-08-18): the first version of this formula had no
noise term. Result: the label became an exact deterministic function of the
same features used as model inputs, so training "solved" it at 100%
validation accuracy in a single boosting round -- textbook label leakage,
not a working risk model. Standard professional response, not a cosmetic
one: any engineered proxy label needs a noise term matching the real-world
uncertainty it's standing in for (this is also why the synthetic dataset in
train.py had one from the start -- that omission here was the actual bug).
The noise makes the *proxy itself* honest about being a proxy; it does not
manufacture real predictive signal. Read finalValidationAccuracy in the
saved metrics as "how well the model recovers a noisy engineered label,"
never as "how well it predicts real agricultural risk outcomes" -- that
claim needs real historical loss/default data we don't have yet.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"
LABEL_NOISE_STD = 6.0  # matches train.py's synthetic-data noise scale, for comparability
RNG_SEED = 42  # fixed seed: noise is randomly *generated* but reproducible run-to-run


def clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def risk_level_from_score(score: float) -> int:
    """Mirrors src/lib/risk.ts's riskLevelFromScore thresholds exactly --
    same function as train.py's, kept in sync deliberately so both the
    synthetic and real pipelines produce labels on the identical scale."""
    if score <= 15:
        return 1
    if score <= 35:
        return 2
    if score <= 70:
        return 3
    if score <= 90:
        return 4
    return 5


def build_dataset() -> pd.DataFrame:
    with open(ARTIFACTS_DIR / "sentinel2_history.json") as f:
        ndvi_history = json.load(f)
    with open(ARTIFACTS_DIR / "era5_history.json") as f:
        weather_history = json.load(f)

    rng = np.random.default_rng(RNG_SEED)
    rows = []
    for region_id, ndvi_months in ndvi_history.items():
        weather_by_month = {(w["year"], w["month"]): w for w in weather_history.get(region_id, [])}
        for entry in ndvi_months:
            key = (entry["year"], entry["month"])
            weather = weather_by_month.get(key)
            if weather is None:
                # Sentinel-2 and ERA5 don't necessarily cover the exact same
                # months (different data availability) -- skip rather than
                # guess. A real pipeline would log/count these gaps.
                continue

            ndvi = entry["ndvi"]
            soil = weather["soilMoisturePct"]
            rain = weather["rainfallMm"]
            temp = weather["temperatureC"]

            drought_index = 100 - soil
            flood_exposure = clip(rain * 12, 0, 100)

            score = clip(
                0.38 * drought_index
                + 0.27 * flood_exposure
                + 0.20 * (100 - soil)
                + 0.15 * (100 - ndvi * 100)
                + rng.normal(0, LABEL_NOISE_STD),
                0,
                100,
            )

            rows.append(
                {
                    "region_id": region_id,
                    "year": entry["year"],
                    "month": entry["month"],
                    "drought_index": round(drought_index, 2),
                    "flood_exposure": round(flood_exposure, 2),
                    "soil_moisture_pct": soil,
                    "vegetation_index": ndvi,
                    "rainfall_mm": rain,
                    "temperature_c": temp,
                    "risk_score": round(score, 2),
                    "risk_level": risk_level_from_score(score),
                }
            )

    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = build_dataset()
    print(f"Assembled {len(df)} real historical samples across {df['region_id'].nunique()} regions")
    print()
    print(df["risk_level"].value_counts().sort_index())
    print()
    print(df.head(10).to_string())
    df.to_csv(ARTIFACTS_DIR / "real_training_data.csv", index=False)
    print(f"\nSaved to {ARTIFACTS_DIR / 'real_training_data.csv'}")
