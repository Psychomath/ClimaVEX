"""ClimaVex ML service — FastAPI, called by the Next.js app over REST.

Serves two things, which are deliberately kept distinct because they carry very
different levels of confidence:

  /score, /index/{region_id}
      The multi-hazard climate-stress index. DETERMINISTIC -- an arithmetic
      function of real satellite and reanalysis measurements, with no model in
      the path. This is what the dashboard's risk scores are.

  /forecast/{region_id}
      The XGBoost drought forecast: next month's soil-moisture anomaly, with
      per-feature TreeSHAP attributions. This is a genuine prediction and comes
      with genuine error bars -- it explains 11% of the variance a climatology
      forecast leaves, and 39% of what persistence leaves.

Keeping them apart matters: a lender reading a risk score should know whether
they are looking at a measurement or a prediction.

Run: ml-service/.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import xgboost as xgb
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dataset import (  # noqa: E402
    ARTIFACTS_DIR,
    FORECAST_HORIZON_MONTHS,
    build_forecast_dataset,
    build_panel,
    latest_forecast_windows,
    score_observation,
)

MODEL_PATH = ARTIFACTS_DIR / "xgb-model.json"
METRICS_PATH = ARTIFACTS_DIR / "xgb-training-run.json"

app = FastAPI(title="ClimaVex ML Service", version="0.2.0")


@lru_cache(maxsize=1)
def get_booster() -> xgb.Booster:
    if not MODEL_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail="No trained model found — run `python train_xgb.py` in ml-service/ first.",
        )
    booster = xgb.Booster()
    booster.load_model(str(MODEL_PATH))
    return booster


@lru_cache(maxsize=1)
def get_panel():
    """Cached: rebuilding the panel reads and re-derives the whole 1822-row
    history, which is wasted work on every request. Restart the service (or
    clear this cache) after a retraining run refreshes the artifacts."""
    return build_panel()


@lru_cache(maxsize=1)
def get_feature_names() -> list[str]:
    return build_forecast_dataset(get_panel()).flat_feature_names


@lru_cache(maxsize=1)
def get_metrics() -> dict:
    if not METRICS_PATH.exists():
        return {}
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


class ClimateIndicators(BaseModel):
    """Absolute readings. The index needs anomalies, so a region id is required
    to look up that region's climatology — the same 40mm of rain is a drought
    signal in Rize and a wet month in Konya, and there is no region-independent
    way to score it."""

    region_id: str
    rainfall_mm: float = Field(ge=0)
    temperature_c: float
    soil_moisture_pct: float = Field(ge=0, le=100)
    vegetation_index: float = Field(ge=-1, le=1)
    month: int = Field(ge=1, le=12)


class SubScores(BaseModel):
    drought: float
    flood: float
    heat: float
    soil: float
    vegetation: float


class IndexResponse(BaseModel):
    regionId: str
    riskScore: float
    riskLevel: int
    subScores: SubScores
    dominantHazard: str
    method: str
    asOf: str | None = None


class ShapContribution(BaseModel):
    feature: str
    value: float
    contribution: float


class ForecastResponse(BaseModel):
    regionId: str
    horizonMonths: int
    targetYear: int
    targetMonth: int
    lastObservedYear: int
    lastObservedMonth: int
    currentSoilAnomaly: float
    predictedSoilAnomaly: float
    direction: str
    interpretation: str
    topContributions: list[ShapContribution]
    baseValue: float
    modelSkill: dict


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "modelAvailable": MODEL_PATH.exists(),
        "metricsAvailable": METRICS_PATH.exists(),
        "regions": int(get_panel().region_id.nunique()) if MODEL_PATH.exists() else 0,
    }


def _score_row(row) -> IndexResponse:
    hazards = {
        "drought": float(row.drought_index),
        "flood": float(row.flood_exposure),
        "heat": float(row.heat_stress),
    }
    return IndexResponse(
        regionId=row.region_id,
        riskScore=round(float(row.risk_score), 1),
        riskLevel=int(row.risk_level),
        subScores=SubScores(
            drought=round(hazards["drought"], 1),
            flood=round(hazards["flood"], 1),
            heat=round(hazards["heat"], 1),
            soil=round(float(row.soil_deficit), 1),
            vegetation=round(float(row.vegetation_stress), 1),
        ),
        dominantHazard=max(hazards, key=hazards.get),
        method="deterministic-index",
        asOf=f"{int(row.year)}-{int(row.month):02d}",
    )


@app.get("/index/{region_id}", response_model=IndexResponse)
def region_index(region_id: str) -> IndexResponse:
    panel = get_panel()
    rows = panel[panel.region_id == region_id].sort_values("date")
    if rows.empty:
        raise HTTPException(status_code=404, detail=f"No history for region '{region_id}'")
    return _score_row(rows.iloc[-1])


@app.post("/score", response_model=IndexResponse)
def score(indicators: ClimateIndicators) -> IndexResponse:
    """Scores arbitrary readings against a region's stored climatology. Used
    for what-if analysis; the dashboard reads /index/{region_id} instead."""
    try:
        result = score_observation(
            region_id=indicators.region_id,
            month=indicators.month,
            rainfall_mm=indicators.rainfall_mm,
            temperature_c=indicators.temperature_c,
            soil_moisture_pct=indicators.soil_moisture_pct,
            vegetation_index=indicators.vegetation_index,
            panel=get_panel(),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return IndexResponse(
        regionId=indicators.region_id,
        riskScore=result["riskScore"],
        riskLevel=result["riskLevel"],
        subScores=SubScores(
            drought=round(result["drought"], 1),
            flood=round(result["flood"], 1),
            heat=round(result["heat"], 1),
            soil=round(result["soil"], 1),
            vegetation=round(result["vegetation"], 1),
        ),
        dominantHazard=result["dominantHazard"],
        method="deterministic-index",
        asOf=None,
    )


@app.get("/forecast/{region_id}", response_model=ForecastResponse)
def forecast(region_id: str) -> ForecastResponse:
    features, meta = latest_forecast_windows(get_panel())
    matches = meta.index[meta.region_id == region_id]
    if len(matches) == 0:
        raise HTTPException(status_code=404, detail=f"No forecast window available for region '{region_id}'")

    position = int(matches[0])
    names = get_feature_names()
    row = features[position : position + 1]
    booster = get_booster()

    predicted = float(booster.predict(xgb.DMatrix(row, feature_names=names))[0])

    # pred_contribs is XGBoost's built-in exact TreeSHAP. The final column is
    # the base value (the model's mean output), and the contributions plus the
    # base value sum exactly to the prediction -- which is the property that
    # makes these attributions defensible in a lending report rather than a
    # plausible-looking ranking.
    contributions = booster.predict(xgb.DMatrix(row, feature_names=names), pred_contribs=True)[0]
    base_value = float(contributions[-1])
    ranked = sorted(
        ({"feature": n, "value": float(v), "contribution": float(c)} for n, v, c in zip(names, row[0], contributions[:-1])),
        key=lambda item: -abs(item["contribution"]),
    )[:6]

    record = meta.iloc[position]
    current = float(record.currentSoilAnomaly)
    change = predicted - current
    direction = "drying" if change < -0.15 else "wetting" if change > 0.15 else "stable"

    if predicted < -1.0:
        interpretation = "Root-zone soil moisture is forecast well below normal — drought stress likely."
    elif predicted < -0.5:
        interpretation = "Root-zone soil moisture is forecast below normal — early drought signal."
    elif predicted > 1.0:
        interpretation = "Root-zone soil moisture is forecast well above normal — saturation and waterlogging risk."
    elif predicted > 0.5:
        interpretation = "Root-zone soil moisture is forecast above normal."
    else:
        interpretation = "Root-zone soil moisture is forecast close to the seasonal normal."

    metrics = get_metrics()
    test_scores = metrics.get("test", {})

    return ForecastResponse(
        regionId=region_id,
        horizonMonths=FORECAST_HORIZON_MONTHS,
        targetYear=int(record.targetYear),
        targetMonth=int(record.targetMonth),
        lastObservedYear=int(record.lastObservedYear),
        lastObservedMonth=int(record.lastObservedMonth),
        currentSoilAnomaly=round(current, 3),
        predictedSoilAnomaly=round(predicted, 3),
        direction=direction,
        interpretation=interpretation,
        topContributions=[ShapContribution(**item) for item in ranked],
        baseValue=round(base_value, 4),
        modelSkill={
            "r2VsClimatology": test_scores.get("r2VsClimatology"),
            "r2VsPersistence": test_scores.get("r2VsPersistence"),
            "correlation": test_scores.get("correlation"),
            "maeSigma": test_scores.get("mae"),
        },
    )


@app.get("/forecast", response_model=list[ForecastResponse])
def forecast_all() -> list[ForecastResponse]:
    _, meta = latest_forecast_windows(get_panel())
    return [forecast(region_id) for region_id in meta.region_id]
