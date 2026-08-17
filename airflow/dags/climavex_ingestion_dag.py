"""ClimaVex weekly ingestion — matches the deck's stated retraining cadence
("Apache Airflow ile modeller haftalık ve yeni veri geldikçe otomatik olarak
yeniden eğitilir": models are retrained weekly and as new data arrives via
Apache Airflow).

Runs ingest.run_full_ingestion (Sentinel-2 + ERA5, merged into one combined
ClimateSnapshot row per region) once a week. Model retraining on top of that
fresh data is a separate, not-yet-built step — see PLAN.md Phase 4.
"""

from __future__ import annotations

from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator

with DAG(
    dag_id="climavex_weekly_ingestion",
    description="Real Sentinel-2 + ERA5 ingestion for all monitored regions",
    schedule="@weekly",
    start_date=datetime(2026, 8, 17),
    catchup=False,
    tags=["climavex", "ingestion"],
) as dag:
    run_ingestion = BashOperator(
        task_id="run_full_ingestion",
        bash_command="cd /opt/ml-service && python -m ingest.run_full_ingestion",
    )
