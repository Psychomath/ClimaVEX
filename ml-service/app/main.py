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

  /regions, /history/{region_id}, /projections/{region_id}
      Read-only views for a client that is NOT this repo's Next.js app and so
      cannot read artifacts/ off disk (the ClimaVex digital-twin web app): which
      regions exist and where, the measured monthly record with its index, and
      the CMIP6 scenario profiles scenarios.py wrote.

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
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dataset import (  # noqa: E402
    ARTIFACTS_DIR,
    FORECAST_HORIZON_MONTHS,
    _one_sided,
    build_forecast_dataset,
    build_panel,
    latest_forecast_windows,
    score_observation,
)
from ingest.regions import REGIONS, TRAINING_REGIONS  # noqa: E402

MODEL_PATH = ARTIFACTS_DIR / "xgb-model.json"
METRICS_PATH = ARTIFACTS_DIR / "xgb-training-run.json"
PROJECTIONS_PATH = ARTIFACTS_DIR / "scenario-projections.json"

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
    # The predicted anomaly on the index's own 0-100 hazard scale (dataset.py's
    # _one_sided, dry tail only): 0 at or above normal, ~68 at -1 sigma, ~95 at
    # -2 sigma. Served so a client never has to invent its own sigma-to-score
    # mapping and drift from the one the index uses.
    droughtStress: float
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
        "serviceVersion": app.version,
        # When the served booster was trained -- the model's version for audit.
        "modelTrainedAt": get_metrics().get("trainedAt"),
    }


class RegionInfo(BaseModel):
    id: str
    name: str
    lat: float
    lng: float
    # False for the training-only regions (ingest/regions.py): they have an
    # index and a forecast, but no CMIP6 projection.
    monitored: bool


@app.get("/regions", response_model=list[RegionInfo])
def regions() -> list[RegionInfo]:
    """Every region with a history, and its centroid -- a client with its own
    farms and coordinates uses this to find the region that covers a point."""
    monitored = {region.id for region in REGIONS}
    observed = set(get_panel().region_id.unique())
    return [
        RegionInfo(id=r.id, name=r.name, lat=r.lat, lng=r.lng, monitored=r.id in monitored)
        for r in TRAINING_REGIONS
        if r.id in observed
    ]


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


class HistoryPoint(IndexResponse):
    """One observed month: the raw measurements beside the index they score to."""

    rainfallMm: float
    temperatureC: float
    soilMoisturePct: float
    vegetationIndex: float


@app.get("/history/{region_id}", response_model=list[HistoryPoint])
def region_history(region_id: str, months: int = Query(12, ge=1, le=120)) -> list[HistoryPoint]:
    """The most recent observed months, oldest first. Months with no usable
    satellite pass are absent rather than interpolated (see load_panel)."""
    panel = get_panel()
    rows = panel[panel.region_id == region_id].sort_values("date").tail(months)
    if rows.empty:
        raise HTTPException(status_code=404, detail=f"No history for region '{region_id}'")
    return [
        HistoryPoint(
            **_score_row(row).model_dump(),
            rainfallMm=round(float(row.rainfall_mm), 2),
            temperatureC=round(float(row.temperature_c), 2),
            soilMoisturePct=round(float(row.soil_moisture_pct), 2),
            vegetationIndex=round(float(row.vegetation_index), 4),
        )
        for row in rows.itertuples()
    ]


class ScenarioProfile(BaseModel):
    scenario: str  # "baseline", "ssp2_4_5", "ssp5_8_5"
    horizon: int | None  # 2030 / 2050; None for the baseline
    period: str | None
    monthlyRisk: list[float]  # 12 values, January first
    meanAnnualRisk: float
    peakRisk: float
    peakMonth: int


class ProjectionsResponse(BaseModel):
    regionId: str
    model: str
    method: str
    baselinePeriod: str
    caveats: list[str]
    profiles: list[ScenarioProfile]


@lru_cache(maxsize=1)
def get_projections() -> dict:
    if not PROJECTIONS_PATH.exists():
        return {}
    return json.loads(PROJECTIONS_PATH.read_text(encoding="utf-8"))


@app.get("/projections/{region_id}", response_model=ProjectionsResponse)
def region_projections(region_id: str) -> ProjectionsResponse:
    """CMIP6 monthly risk profiles for one monitored region, exactly as
    scenarios.py wrote them -- reshaped, never recomputed."""
    report = get_projections()
    series = report.get("series", {})
    if region_id not in series.get("baseline", {}):
        raise HTTPException(status_code=404, detail=f"No scenario projection for region '{region_id}'")

    profiles = []
    for key, by_region in series.items():
        scenario, _, horizon = key.partition("|")
        monthly = [float(by_region[region_id][str(month)]) for month in range(1, 13)]
        profiles.append(
            ScenarioProfile(
                scenario=scenario,
                horizon=int(horizon) if horizon else None,
                period=report.get("horizons", {}).get(horizon),
                monthlyRisk=monthly,
                meanAnnualRisk=round(sum(monthly) / 12, 1),
                peakRisk=max(monthly),
                peakMonth=monthly.index(max(monthly)) + 1,
            )
        )

    return ProjectionsResponse(
        regionId=region_id,
        model=report["model"],
        method=report["method"],
        baselinePeriod=report["baselinePeriod"],
        caveats=report.get("caveats", []),
        profiles=profiles,
    )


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
        droughtStress=round(float(_one_sided(np.array([-predicted]))[0]), 1),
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
