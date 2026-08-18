# Extends the official Airflow image with ml-service's Python dependencies
# installed directly into it, so DAG tasks can run our ingestion scripts
# in-process (via BashOperator + `python -m`) without Docker-in-Docker
# complexity. Trade-off, made deliberately for this project's scale: ml-service's
# deps (xgboost, pandas, xarray, ...) live inside Airflow's own image rather
# than a fully isolated per-task container — simpler to run and reason about
# for a handful of scheduled tasks; revisit with DockerOperator/KubernetesExecutor
# if this ever needs real task isolation or scales beyond a few DAGs.
#
# Using -slim, not the default tag: the default image bundles many community
# providers (including Snowflake and Google Cloud, which this project uses
# neither of) pinned to old pandas/numpy — that fought our modern
# xarray/numpy stack through several rounds of version-pin whack-a-mole
# before landing on "just don't install providers we don't need" as the
# actual fix. Slim has none of that baggage.
FROM apache/airflow:slim-2.10.4-python3.12

USER airflow

# --chown on every COPY here, not just the last one: Docker's COPY always
# writes as root during the build regardless of the active USER directive
# (that only governs RUN/CMD/ENTRYPOINT) — omitting it on this first COPY is
# exactly what left /opt/ml-service itself root-owned, which then blocked
# the airflow user from creating *any* new entry under it later (artifacts/),
# even though the specific files that first COPY touched were readable.
COPY --chown=airflow:root ml-service/requirements.txt /opt/ml-service/requirements.txt
RUN pip install --no-cache-dir -r /opt/ml-service/requirements.txt \
 && pip check

COPY --chown=airflow:root ml-service/ingest /opt/ml-service/ingest

# Real bug found 2026-08-18: this Dockerfile copied ONLY ingest/, but the
# weekly retraining DAG's BashOperators (climavex_retraining_dag.py) run
# build_history.py, train_xgb.py, train_lstm.py, validate_events.py,
# backfill_db.py, scenarios.py, finance_report.py and simulate.py -- every one
# of them a root-level ml-service script, none of which existed in the built
# image. The image ran /score and /forecast fine and would have failed the
# instant Airflow tried to retrain anything. Glob rather than an explicit
# list, so a new root-level script doesn't silently repeat this.
COPY --chown=airflow:root ml-service/*.py /opt/ml-service/

# Real soil texture (ingest/soil_properties.py output), baked in rather than
# refetched weekly: SoilGrids texture doesn't change week to week, same
# reasoning build_projections.py is deliberately excluded from this DAG for
# CMIP6 deltas. build_history.py's refresh_history task reads this at
# runtime and would fail without it.
COPY --chown=airflow:root ml-service/artifacts/soil_profiles.json /opt/ml-service/artifacts/soil_profiles.json

# Ingestion writes local artifacts (downloaded NetCDF files etc.) under
# artifacts/ at runtime — created here so it exists (and, now that the
# parent is correctly owned, this actually succeeds).
RUN mkdir -p /opt/ml-service/artifacts
