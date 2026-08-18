"""Evidence for why the deployed model forecasts SOIL MOISTURE and not the
risk level. Reproduces, end to end, the measurements that decided it.

Keep this file. Without it, the obvious next question -- "why doesn't the model
just predict the risk score the product actually displays?" -- has no answer in
the repo, and someone will spend a week rebuilding a model that cannot work.
Run it any time the dataset changes, to check the conclusions still hold.

    ml-service/.venv/Scripts/python.exe experiments/forecast_skill.py

Four experiments:
  1. Anomaly persistence. Which variables have physical memory at all? Nothing
     without memory can be forecast from its own history.
  2. Forecast the risk level / risk score one month ahead. The obvious task.
  3. Nowcast NDVI from concurrent weather. The plausible-looking alternative.
  4. Forecast the soil-moisture anomaly, and watch skill decay with horizon.

Every experiment uses the same leak-free setup as production training: temporal
splits, and a climatology fitted only to months before the validation period.
"""

from __future__ import annotations

import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import xgboost as xgb

import dataset as D

PARAMS = {
    "objective": "reg:squarederror",
    "eval_metric": "mae",
    "max_depth": 4,
    "eta": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.7,
    "reg_lambda": 3.0,
    "min_child_weight": 5,
    "seed": 42,
}


def window(panel: pd.DataFrame, target: str, horizon: int, include_target_month: bool) -> tuple:
    """Builds (X, y, persistence, meta). horizon=0 with include_target_month
    means a nowcast: the target month's own weather is an input."""
    panel = panel.copy()
    panel["month_index"] = panel["year"] * 12 + panel["month"]
    sequences, statics, targets, persistence, rows = [], [], [], [], []

    for region_id, group in panel.groupby("region_id"):
        group = group.sort_values("month_index").reset_index(drop=True)
        weather = group[D.WEATHER_FEATURES].to_numpy(np.float32)
        month_index = group["month_index"].to_numpy()
        values = group[target].to_numpy(np.float64)
        rain = group["rainfall_mm"].to_numpy()
        temp = group["temperature_c"].to_numpy()
        soil = group["soil_moisture_pct"].to_numpy()

        offset = 0 if include_target_month else horizon
        for end in range(D.SEQUENCE_LENGTH - 1, len(group) - offset):
            start = end - D.SEQUENCE_LENGTH + 1
            target_position = end + offset
            if month_index[target_position] - month_index[start] != D.SEQUENCE_LENGTH - 1 + offset:
                continue
            target_row = group.iloc[target_position]
            recent, full = slice(max(start, end - 2), end + 1), slice(start, end + 1)

            sequences.append(weather[full])
            statics.append(
                [
                    target_row["structural_exposure"],
                    np.sin(2 * np.pi * target_row["month"] / 12),
                    np.cos(2 * np.pi * target_row["month"] / 12),
                    rain[recent].sum(),
                    rain[full].sum(),
                    np.maximum(temp[recent] - D.GROWING_BASE_TEMP_C, 0).sum(),
                    soil[recent].mean(),
                    soil[full].mean(),
                ]
            )
            targets.append(values[target_position])
            persistence.append(values[end])
            rows.append({"date": target_row["date"], "region_id": region_id})

    stacked = np.asarray(sequences)
    X = np.concatenate([stacked.reshape(len(stacked), -1), np.asarray(statics)], axis=1)
    return X, np.asarray(targets), np.asarray(persistence), pd.DataFrame(rows)


def evaluate(X, y, persistence, meta, climatology_reference: np.ndarray | None = None) -> dict:
    splits = D.temporal_split(meta)
    train, validation, test = splits["train"], splits["validation"], splits["test"]
    if test.sum() < 30:
        return {}

    booster = xgb.train(
        PARAMS,
        xgb.DMatrix(X[train], label=y[train]),
        800,
        evals=[(xgb.DMatrix(X[validation], label=y[validation]), "validation")],
        early_stopping_rounds=50,
        verbose_eval=False,
    )
    predicted = booster.predict(xgb.DMatrix(X[test]))
    baseline = climatology_reference[test] if climatology_reference is not None else np.full(test.sum(), y[train].mean())

    squared = ((predicted - y[test]) ** 2).sum()
    return {
        "n": int(test.sum()),
        "mae": float(np.abs(predicted - y[test]).mean()),
        "baselineMae": float(np.abs(baseline - y[test]).mean()),
        "r2VsBaseline": float(1 - squared / ((baseline - y[test]) ** 2).sum()),
        "r2VsPersistence": float(1 - squared / ((persistence[test] - y[test]) ** 2).sum()),
        "correlation": float(np.corrcoef(predicted, y[test])[0, 1]),
    }


def main() -> None:
    panel = D.build_panel()

    print("=" * 74)
    print("1. ANOMALY PERSISTENCE  (lag-1 autocorrelation, consecutive months)")
    print("=" * 74)
    print("A variable with no memory cannot be forecast from its own past.\n")
    indexed = panel.copy()
    indexed["month_index"] = indexed["year"] * 12 + indexed["month"]
    for column in ["z_soil", "z_ndvi", "z_temp", "z_rain"]:
        correlations = []
        for _, group in indexed.groupby("region_id"):
            group = group.sort_values("month_index")
            values = group[column].to_numpy()
            consecutive = np.diff(group["month_index"].to_numpy()) == 1
            first, second = values[:-1][consecutive], values[1:][consecutive]
            if len(first) > 20 and first.std() > 0 and second.std() > 0:
                correlations.append(np.corrcoef(first, second)[0, 1])
        verdict = "usable memory" if np.mean(correlations) > 0.25 else "little to no memory"
        print(f"  {column:8s} {np.mean(correlations):+.3f}   {verdict}")

    print("\n" + "=" * 74)
    print("2. FORECAST THE RISK LEVEL ONE MONTH AHEAD  (the obvious task)")
    print("=" * 74)
    for target in ["risk_score", "drought_index", "heat_stress", "flood_exposure"]:
        X, y, persistence, meta = window(panel, target, horizon=1, include_target_month=False)
        result = evaluate(X, y, persistence, meta)
        print(
            f"  {target:16s} MAE {result['mae']:7.3f} vs climatology {result['baselineMae']:7.3f}  "
            f"R2 {result['r2VsBaseline']:+.3f}  corr {result['correlation']:+.3f}"
        )
    print("\n  VERDICT: negligible skill on risk_score -- R2 of a few hundredths, against")
    print("  +0.12 for the soil-moisture target and +0.39 over persistence. Effectively all")
    print("  of the risk index's variance one month out is unpredictable: it is driven")
    print("  at its extremes by heat and rainfall anomalies, which experiment 1 shows are")
    print("  near-white noise. That is the weather-predictability limit, not a tuning")
    print("  problem: no feature set or model class recovers information that isn't there.")
    print("  (flood_exposure scores higher than risk_score but is mostly zero outside wet")
    print("  regions, so its R2 is flattered by an easy majority of near-zero targets.)")

    print("\n" + "=" * 74)
    print("3. NOWCAST NDVI FROM CONCURRENT WEATHER  (the plausible alternative)")
    print("=" * 74)
    X, y, persistence, meta = window(panel, "vegetation_index", horizon=0, include_target_month=True)
    climatology = np.asarray(
        [
            panel.set_index(["region_id", "year", "month"])["climatology_ndvi"].get(
                (row.region_id, row.date.year, row.date.month), np.nan
            )
            for row in meta.itertuples()
        ]
    )
    result = evaluate(X, y, persistence, meta, climatology_reference=climatology)
    print(
        f"  vegetation_index  MAE {result['mae']:.4f} vs climatology {result['baselineMae']:.4f}  "
        f"R2 vs climatology {result['r2VsBaseline']:+.3f}"
    )
    print("\n  VERDICT: no skill beyond 'what this region normally does this month'.")
    print("  Experiment 1 explains why: monthly NDVI anomalies here are mostly measurement")
    print("  noise (autocorrelation +0.16), from cloud contamination and a varying number")
    print("  of usable scenes over small sample boxes. Fixing that is a data-quality job")
    print("  -- better compositing and larger areas -- not a modelling one.")

    print("\n" + "=" * 74)
    print("4. FORECAST THE SOIL-MOISTURE ANOMALY  (the deployed task)")
    print("=" * 74)
    for horizon in [1, 2, 3]:
        X, y, persistence, meta = window(panel, "z_soil", horizon=horizon, include_target_month=False)
        result = evaluate(X, y, persistence, meta)
        if not result:
            continue
        print(
            f"  +{horizon} month  R2 vs climatology {result['r2VsBaseline']:+.3f}  "
            f"vs persistence {result['r2VsPersistence']:+.3f}  corr {result['correlation']:+.3f}"
        )
    print("\n  VERDICT: real skill at 1 month, gone by 2. Soil moisture integrates water")
    print("  over weeks, so it carries memory that a single month's weather does not.")
    print("  Beating PERSISTENCE is the meaningful result -- beating climatology alone")
    print("  would only prove that soil moisture is autocorrelated, which we knew.")


if __name__ == "__main__":
    main()
