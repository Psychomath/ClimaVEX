"""ClimaVex weekly model retraining — the second half of the deck's stated
cadence ("modeller haftalık ve yeni veri geldikçe otomatik olarak yeniden
eğitilir": models are retrained weekly and as new data arrives).

climavex_weekly_ingestion keeps the DATABASE current. This DAG keeps the MODEL
current, which is a separate concern: ingestion writes one new snapshot row per
region per week, while retraining needs the full multi-year history rebuilt,
the model refitted, and the risk index recomputed across every month.

The pipeline, in dependency order:

    refresh_history --> train_xgboost --> train_lstm --> backfill_scores
                    |-> validate_events
                    +-> project_scenarios --> finance_report
                                          +-> monte_carlo

  refresh_history   Re-pulls Sentinel-2 and ERA5 for all 18 training regions.
                    The slow step (~10 min), and the reason this runs weekly
                    rather than nightly.
  train_xgboost     Refits the deployed drought-forecast model and rewrites
                    the SHAP attributions the dashboard reads.
  train_lstm        Refits the sequence model on identical splits, so the
                    "does sequence structure help?" comparison stays honest
                    against current data instead of quietly going stale.
  validate_events   Re-runs the documented-event backtest. If the index stops
                    responding to known droughts and floods after a data or
                    formula change, this is what catches it.
  backfill_scores   Recomputes the risk index for every month and rewrites the
                    app's risk_scores rows.
  project_scenarios Re-applies the stored CMIP6 deltas to the refreshed record.
  finance_report    Recomputes default probabilities, premiums and subsidies.
  monte_carlo       Re-runs the portfolio loss simulation under every scenario.

WHY RETRAINING IS SCHEDULED AFTER INGESTION RATHER THAN TRIGGERED BY IT: they
are independent. Ingestion failing should not block a retrain on the history
that already exists, and a retrain failing must never stop the dashboard's
data from staying current. Sunday 03:00 leaves the Saturday ingestion run time
to finish first in the normal case, without creating a hard dependency.

The climatology reference period in dataset.py is deliberately NOT advanced by
this DAG. Moving the baseline automatically would silently redefine what
"normal" means, and every historical anomaly and risk score with it. That is a
judgement call for a person, not a scheduler.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

ML_SERVICE = "cd /opt/ml-service && "

default_args = {
    "retries": 1,
    # API-bound tasks: a retry that fires immediately just hits the same
    # transient CDS or Copernicus failure again.
    "retry_delay": timedelta(minutes=10),
}

with DAG(
    dag_id="climavex_weekly_retraining",
    description="Rebuild the dataset, retrain both models, revalidate, and recompute risk scores and the financial layer",
    schedule="0 3 * * 0",  # Sundays 03:00
    start_date=datetime(2026, 8, 18),
    catchup=False,
    default_args=default_args,
    max_active_runs=1,  # two concurrent runs would race on the same artifact files
    tags=["climavex", "training"],
) as dag:
    refresh_history = BashOperator(
        task_id="refresh_history",
        bash_command=f"{ML_SERVICE}python build_history.py",
        # Generous: 18 ERA5 requests queue server-side at CDS and their wait
        # depends on load, not on anything this DAG controls.
        execution_timeout=timedelta(minutes=60),
    )

    train_xgboost = BashOperator(
        task_id="train_xgboost",
        bash_command=f"{ML_SERVICE}python train_xgb.py",
        execution_timeout=timedelta(minutes=20),
    )

    train_lstm = BashOperator(
        task_id="train_lstm",
        bash_command=f"{ML_SERVICE}python train_lstm.py",
        execution_timeout=timedelta(minutes=30),
    )

    validate_events = BashOperator(
        task_id="validate_events",
        bash_command=f"{ML_SERVICE}python validate_events.py",
        execution_timeout=timedelta(minutes=10),
    )

    backfill_scores = BashOperator(
        task_id="backfill_scores",
        bash_command=f"{ML_SERVICE}python backfill_db.py",
        execution_timeout=timedelta(minutes=15),
    )

    # --- Phase 5: financial layer ------------------------------------------
    # Deliberately NOT including build_projections.py. CMIP6 deltas describe
    # multi-decade climate change and do not move week to week, so re-downloading
    # 36 multi-decade requests every Sunday would spend a large amount of CDS
    # quota to recompute a number that cannot have changed. Run it by hand when
    # the region set, the model, or the horizon windows change.
    project_scenarios = BashOperator(
        task_id="project_scenarios",
        bash_command=f"{ML_SERVICE}python scenarios.py",
        execution_timeout=timedelta(minutes=15),
    )

    finance_report = BashOperator(
        task_id="finance_report",
        bash_command=f"{ML_SERVICE}python finance_report.py",
        execution_timeout=timedelta(minutes=10),
    )

    monte_carlo = BashOperator(
        task_id="monte_carlo",
        bash_command=f"{ML_SERVICE}python simulate.py",
        execution_timeout=timedelta(minutes=20),
    )

    # train_lstm runs after train_xgboost rather than beside it because it
    # reads the XGBoost run's test scores to write the comparison block.
    refresh_history >> train_xgboost >> train_lstm >> backfill_scores
    refresh_history >> validate_events

    # The financial layer reads the risk index, so it waits for the refreshed
    # history. finance_report and monte_carlo both need the projections, since
    # the simulation shifts its scenarios by them.
    refresh_history >> project_scenarios >> [finance_report, monte_carlo]
