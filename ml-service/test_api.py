"""Smoke check for app/main.py against the committed artifacts.

Run: .venv/bin/python test_api.py   (from ml-service/)

Calls the route functions directly -- they are plain functions, so this needs
no HTTP client and no running server.
"""

from fastapi import HTTPException

from app.main import forecast, health, region_history, region_index, region_projections, regions

assert health()["modelTrainedAt"], "served model has no training timestamp"

listed = regions()
assert len(listed) == health()["regions"] == 18
assert sum(r.monitored for r in listed) == 6

forecasts = 0

for region in listed:
    index = region_index(region.id)
    assert 0 <= index.riskScore <= 100

    history = region_history(region.id, months=12)
    assert len(history) == 12
    assert [h.asOf for h in history] == sorted(h.asOf for h in history), "history must be oldest first"
    # The last history month IS the index: one source of truth, two views.
    assert history[-1].asOf == index.asOf and history[-1].riskScore == index.riskScore

    try:
        predicted = forecast(region.id)
    except HTTPException as missing:
        # A gap in the last six observed months means no forecast window
        # (latest_forecast_windows) -- a 404, never an invented prediction.
        assert missing.status_code == 404
    else:
        forecasts += 1
        assert 0 <= predicted.droughtStress <= 100
        # Dry tail only: a forecast at or above normal carries no drought stress.
        assert (predicted.droughtStress > 0) == (predicted.predictedSoilAnomaly < 0)

    if region.monitored:
        projection = region_projections(region.id)
        assert {p.scenario for p in projection.profiles} == {"baseline", "ssp2_4_5", "ssp5_8_5"}
        assert all(len(p.monthlyRisk) == 12 for p in projection.profiles)

assert forecasts > 0
print(f"ok: {len(listed)} regions, {forecasts} with a forecast window")
