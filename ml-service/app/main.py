"""ClimaVex ML service — FastAPI, called by the Next.js app over REST.

Currently serves the synthetic-placeholder model trained by train.py (see
that file's docstring for why). The scoring logic/shape is real; only the
training data is a placeholder pending Phase 3 dataset access.

Run: ml-service/.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import xgboost as xgb
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "model.json"
METRICS_PATH = ARTIFACTS_DIR / "latest-training-run.json"
FEATURES = ["drought_index", "flood_exposure", "soil_moisture_pct", "vegetation_index", "rainfall_mm", "temperature_c"]

app = FastAPI(title="ClimaVex ML Service", version="0.1.0")

_booster: xgb.Booster | None = None


def get_booster() -> xgb.Booster:
    global _booster
    if _booster is None:
        if not MODEL_PATH.exists():
            raise HTTPException(
                status_code=503,
                detail="No trained model found — run `python train.py` in ml-service/ first.",
            )
        _booster = xgb.Booster()
        _booster.load_model(str(MODEL_PATH))
    return _booster


class ClimateIndicators(BaseModel):
    drought_index: float = Field(ge=0, le=100)
    flood_exposure: float = Field(ge=0, le=100)
    soil_moisture_pct: float = Field(ge=0, le=100)
    vegetation_index: float = Field(ge=0, le=1)
    rainfall_mm: float = Field(ge=0)
    temperature_c: float


class RiskScoreResponse(BaseModel):
    riskLevel: int
    levelProbabilities: dict[str, float]
    modelStatus: str


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "modelAvailable": MODEL_PATH.exists(),
        "metricsAvailable": METRICS_PATH.exists(),
    }


@app.post("/score", response_model=RiskScoreResponse)
def score(indicators: ClimateIndicators) -> RiskScoreResponse:
    booster = get_booster()
    row = np.array([[getattr(indicators, f) for f in FEATURES]])
    dmatrix = xgb.DMatrix(row, feature_names=FEATURES)
    probabilities = booster.predict(dmatrix)[0]

    status = "synthetic_placeholder"
    if METRICS_PATH.exists():
        run = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
        status = run.get("status", status)

    return RiskScoreResponse(
        riskLevel=int(np.argmax(probabilities)) + 1,  # back to 1-5
        levelProbabilities={str(i + 1): float(p) for i, p in enumerate(probabilities)},
        modelStatus=status,
    )
