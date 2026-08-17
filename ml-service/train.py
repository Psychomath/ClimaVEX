"""ClimaVex risk-scoring model — PLACEHOLDER training run on synthetic data.

Why synthetic: the deck names three real data sources (Sentinel-2/NASA MODIS,
MGM, IPCC) but Phase 3 ingestion is blocked on Sahil registering accounts
(Copernicus, Earthdata, CDS) and resolving MGM access — see PLAN.md. This
script exists so the training + metrics-logging + accuracy/loss-curve
pipeline is built, working, and demonstrable *now*, on data generated from
the same climate-indicator → risk-level relationships used in the seeded demo
regions (src/lib/mock-data.ts). Swap `generate_synthetic_dataset()` for a real
loader once Phase 3 lands; nothing else in this file should need to change.

Usage:
    ml-service/.venv/Scripts/python.exe train.py
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import xgboost as xgb
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"
FEATURES = [
    "drought_index",
    "flood_exposure",
    "soil_moisture_pct",
    "vegetation_index",
    "rainfall_mm",
    "temperature_c",
]

# The six seeded demo regions (src/lib/mock-data.ts), used as archetypes to
# sample synthetic variations around — not the training set itself.
REGION_ARCHETYPES = [
    # name, drought, flood, soil_moisture, veg_index, rainfall_mm, temp_c
    ("karaman_wheat", 91, 7, 68, 0.24, 198, 24.1),
    ("antalya_greenhouse", 60, 88, 91, 0.30, 232, 22.4),
    ("izmir_olive", 22, 4, 74, 0.61, 610, 17.8),
    ("konya_wheat_district", 58, 11, 55, 0.41, 315, 20.9),
    ("sanliurfa_cotton", 84, 15, 39, 0.19, 142, 27.6),
    ("central_anatolia_mixed", 53, 18, 58, 0.38, 288, 19.6),
]


def risk_level_from_score(score: np.ndarray) -> np.ndarray:
    """Mirrors src/lib/risk.ts's riskLevelFromScore thresholds exactly."""
    level = np.select(
        [score <= 15, score <= 35, score <= 70, score <= 90],
        [1, 2, 3, 4],
        default=5,
    )
    return level


def generate_synthetic_dataset(n_samples: int, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    rows = []
    scores = []

    for _ in range(n_samples):
        _, drought, flood, soil, veg, rain, temp = REGION_ARCHETYPES[rng.integers(0, len(REGION_ARCHETYPES))]

        # Gaussian jitter around the archetype so samples aren't just six
        # repeated points, clipped to each variable's real-world range.
        drought = float(np.clip(drought + rng.normal(0, 14), 0, 100))
        flood = float(np.clip(flood + rng.normal(0, 12), 0, 100))
        soil = float(np.clip(soil + rng.normal(0, 10), 0, 100))
        veg = float(np.clip(veg + rng.normal(0, 0.08), 0, 1))
        rain = float(np.clip(rain + rng.normal(0, 60), 20, 900))
        temp = float(np.clip(temp + rng.normal(0, 2.5), 5, 40))

        # Synthetic "ground truth" risk score: a weighted combination of the
        # same drivers the deck's risk card highlights (drought/flood/soil/
        # yield-via-vegetation), plus noise — a stand-in for real historical
        # loss/default outcomes, which Phase 3 will eventually supply.
        raw = (
            0.38 * drought
            + 0.27 * flood
            + 0.20 * (100 - soil)
            + 0.15 * (100 - veg * 100)
            + rng.normal(0, 6)
        )
        score = float(np.clip(raw, 0, 100))

        rows.append([drought, flood, soil, veg, rain, temp])
        scores.append(score)

    X = np.array(rows)
    scores_arr = np.array(scores)
    y = risk_level_from_score(scores_arr) - 1  # XGBoost wants 0-indexed classes
    return X, y


@dataclass
class TrainingRun:
    metrics_path: Path
    model_path: Path


def train() -> TrainingRun:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    X, y = generate_synthetic_dataset(n_samples=4000)
    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

    dtrain = xgb.DMatrix(X_train, label=y_train, feature_names=FEATURES)
    dval = xgb.DMatrix(X_val, label=y_val, feature_names=FEATURES)

    params = {
        "objective": "multi:softprob",
        "num_class": 5,
        "eval_metric": ["mlogloss", "merror"],
        "max_depth": 4,
        "eta": 0.1,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "seed": 42,
    }

    evals_result: dict = {}
    booster = xgb.train(
        params,
        dtrain,
        num_boost_round=150,
        evals=[(dtrain, "train"), (dval, "validation")],
        evals_result=evals_result,
        early_stopping_rounds=20,
        verbose_eval=False,
    )

    val_pred = np.argmax(booster.predict(dval), axis=1)
    final_accuracy = accuracy_score(y_val, val_pred)
    report = classification_report(y_val, val_pred, output_dict=True, zero_division=0)

    train_mlogloss = evals_result["train"]["mlogloss"]
    val_mlogloss = evals_result["validation"]["mlogloss"]
    train_merror = evals_result["train"]["merror"]
    val_merror = evals_result["validation"]["merror"]

    metrics = {
        "trainedAt": datetime.now(timezone.utc).isoformat(),
        "status": "SYNTHETIC_PLACEHOLDER",
        "note": (
            "Trained on synthetic data generated from the 6 seeded demo regions' "
            "climate-indicator patterns, NOT real Sentinel-2/MODIS/MGM/IPCC data. "
            "Phase 3 ingestion is blocked pending dataset access — see PLAN.md. "
            "Replace generate_synthetic_dataset() with a real loader once that lands."
        ),
        "features": FEATURES,
        "numSamples": int(len(y)),
        "numTrainSamples": int(len(y_train)),
        "numValidationSamples": int(len(y_val)),
        "params": {k: v for k, v in params.items() if k != "eval_metric"},
        "bestIteration": int(booster.best_iteration),
        "rounds": list(range(1, len(train_mlogloss) + 1)),
        "trainLoss": train_mlogloss,
        "validationLoss": val_mlogloss,
        "trainAccuracy": [1 - e for e in train_merror],
        "validationAccuracy": [1 - e for e in val_merror],
        "finalValidationAccuracy": float(final_accuracy),
        "classificationReport": report,
        "featureImportance": booster.get_score(importance_type="gain"),
    }

    metrics_path = ARTIFACTS_DIR / "latest-training-run.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    model_path = ARTIFACTS_DIR / "model.json"
    booster.save_model(str(model_path))

    print(f"Trained on {len(y)} synthetic samples ({len(y_train)} train / {len(y_val)} validation)")
    print(f"Best iteration: {booster.best_iteration}")
    print(f"Final validation accuracy: {final_accuracy:.4f}")
    print(f"Metrics written to {metrics_path}")
    print(f"Model written to {model_path}")

    return TrainingRun(metrics_path=metrics_path, model_path=model_path)


if __name__ == "__main__":
    train()
