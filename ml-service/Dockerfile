# Standalone image for the FastAPI service (app/main.py) -- the always-on
# process that serves /score, /index/{id} and /forecast/{id} to the Next.js
# app. This is DIFFERENT from airflow/Dockerfile, which bakes ml-service into
# the Airflow image so the weekly retraining DAG can run its scripts; that
# image is never meant to serve HTTP traffic, and this one is never meant to
# retrain anything. Two images because they have almost no dependency overlap
# -- see requirements-serve.txt for why this one skips torch/shap/cdsapi/xarray.
#
# What's baked in: app/main.py, dataset.py (its one local import), and the
# committed artifacts it reads at request time -- the XGBoost model, its
# training-run metrics, and the two history JSON files build_panel() loads
# directly off disk. No .env, no database connection: everything this service
# needs ships in the image.
FROM python:3.12-slim

WORKDIR /opt/ml-service

# --- Dependencies first, so a code-only change doesn't invalidate this layer ---
COPY requirements-serve.txt .
RUN pip install --no-cache-dir -r requirements-serve.txt

# --- Code ---
COPY app/ app/
COPY dataset.py .

# --- Artifacts app/main.py reads at request time (see dataset.py's load_panel
# and app/main.py's MODEL_PATH/METRICS_PATH) ---
COPY artifacts/xgb-model.json artifacts/xgb-model.json
COPY artifacts/xgb-training-run.json artifacts/xgb-training-run.json
COPY artifacts/history/ artifacts/history/

EXPOSE 8001

# No --reload (that's for local dev, in the module docstring's run command) and
# no localhost-only binding -- 0.0.0.0 so the container's port mapping/Docker
# network actually reaches it, matching how airflow reaches db/airflow-db by
# service name rather than localhost in docker-compose.yml.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
