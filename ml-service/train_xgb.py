"""XGBoost drought-forecast model with TreeSHAP explanations.

Predicts a region's ROOT-ZONE (ERA5 layer 2, 7-28cm) soil-moisture anomaly one
month ahead from the previous six months of weather and soil water -- agricultural drought early warning. See ForecastDataset in
dataset.py for the measurements behind that target choice, and
experiments/forecast_skill.py for the two tasks that were tried first and
rejected for having no skill.

Supersedes train.py (synthetic data) and train_real.py (target was a formula
over the model's own inputs, plus a shuffled CV split on autocorrelated data).

Read the metrics in this order:
  1. r2VsPersistence on TEST. The hard baseline: soil moisture is
     autocorrelated, so "next month looks like this month" is already decent.
     Beating it is the whole justification for the model existing.
  2. r2VsClimatology on TEST. The easy baseline (predict a normal month).
  3. correlation. Predicted vs observed anomaly.
The test split is 2025-08 onward and is scored exactly once, at the end.
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
from datetime import datetime, timezone

import numpy as np
import shap
import xgboost as xgb

from dataset import (
    ARTIFACTS_DIR,
    CLIMATOLOGY_REFERENCE_END,
    FORECAST_HORIZON_MONTHS,
    FORECAST_TARGET,
    SEQUENCE_LENGTH,
    build_forecast_dataset,
    expanding_window_splits,
    skill_scores,
    temporal_split,
)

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
NUM_ROUNDS = 800
EARLY_STOPPING = 50


def fit(X_train, y_train, X_val, y_val, names, evals_result=None) -> xgb.Booster:
    return xgb.train(
        PARAMS,
        xgb.DMatrix(X_train, label=y_train, feature_names=names),
        num_boost_round=NUM_ROUNDS,
        evals=[
            (xgb.DMatrix(X_train, label=y_train, feature_names=names), "train"),
            (xgb.DMatrix(X_val, label=y_val, feature_names=names), "validation"),
        ],
        evals_result=evals_result if evals_result is not None else {},
        early_stopping_rounds=EARLY_STOPPING,
        verbose_eval=False,
    )


def main() -> None:
    data = build_forecast_dataset()
    X, y, names = data.flat, data.targets, data.flat_feature_names
    splits = temporal_split(data.meta)

    print(f"Target: {FORECAST_TARGET} at +{FORECAST_HORIZON_MONTHS} month")
    print(f"{len(y)} samples, {X.shape[1]} features ({SEQUENCE_LENGTH} months x 8 weather/soil + 8 cumulative)")
    print(f"Climatology reference: months before {CLIMATOLOGY_REFERENCE_END}")
    for name, mask in splits.items():
        span = data.meta.loc[mask, "date"]
        print(f"  {name:11s} {mask.sum():5d}  {span.min():%Y-%m} to {span.max():%Y-%m}")

    print("\n=== Expanding-window CV (each fold trains only on earlier months) ===")
    fold_rows = []
    for i, (train_mask, val_mask) in enumerate(expanding_window_splits(data.meta), start=1):
        booster = fit(X[train_mask], y[train_mask], X[val_mask], y[val_mask], names)
        scores = skill_scores(
            booster.predict(xgb.DMatrix(X[val_mask], feature_names=names)),
            y[val_mask],
            data.persistence[val_mask],
        )
        fold_rows.append(scores)
        print(
            f"  fold {i}: train {train_mask.sum():4d} -> val {val_mask.sum():4d}  "
            f"R2 vs clim {scores['r2VsClimatology']:+.3f}  vs persist {scores['r2VsPersistence']:+.3f}  "
            f"corr {scores['correlation']:+.3f}"
        )
    mean_clim = float(np.mean([r["r2VsClimatology"] for r in fold_rows]))
    mean_pers = float(np.mean([r["r2VsPersistence"] for r in fold_rows]))
    print(f"  mean R2 vs climatology {mean_clim:+.3f} | vs persistence {mean_pers:+.3f}")

    print("\n=== Final model ===")
    evals_result: dict = {}
    booster = fit(
        X[splits["train"]], y[splits["train"]], X[splits["validation"]], y[splits["validation"]], names, evals_result
    )

    test = splits["test"]
    test_pred = booster.predict(xgb.DMatrix(X[test], feature_names=names))
    test_scores = skill_scores(test_pred, y[test], data.persistence[test])

    print(f"  best iteration          {booster.best_iteration}")
    print(f"  TEST MAE                {test_scores['mae']:.4f} sigma")
    print(f"  climatology MAE         {test_scores['climatologyMae']:.4f}")
    print(f"  persistence MAE         {test_scores['persistenceMae']:.4f}")
    print(f"  R2 vs climatology       {test_scores['r2VsClimatology']:+.3f}")
    print(f"  R2 vs persistence       {test_scores['r2VsPersistence']:+.3f}   <- the number that matters")
    print(f"  correlation             {test_scores['correlation']:+.3f}")

    print("\n=== TreeSHAP ===")
    # shap.TreeExplainer on an XGBoost booster runs exact TreeSHAP, not the
    # sampling approximation KernelSHAP would need. These are exact Shapley
    # values for this model.
    explainer = shap.TreeExplainer(booster)
    shap_values = np.asarray(explainer.shap_values(X[test]))
    mean_abs = np.abs(shap_values).mean(axis=0)
    ranked = sorted(zip(names, mean_abs), key=lambda kv: -kv[1])
    print("  Top 12 features by mean |SHAP|:")
    for name, value in ranked[:12]:
        print(f"    {name:32s} {value:.5f}")

    by_lag: dict[str, float] = {}
    for name, value in zip(names, mean_abs):
        key = name.split("__")[1] if "__" in name else "cumulative"
        by_lag[key] = by_lag.get(key, 0.0) + float(value)
    print("  Attribution by month offset:")
    for key in sorted(by_lag, key=lambda k: (k == "cumulative", k)):
        print(f"    {key:12s} {by_lag[key]:.5f}")

    metrics = {
        "trainedAt": datetime.now(timezone.utc).isoformat(),
        "model": "xgboost",
        "status": "REAL_DATA",
        "task": "drought-forecast",
        "taskDescription": (
            f"Predict a region's root-zone (7-28cm) soil-moisture anomaly ({FORECAST_TARGET}, in standard deviations "
            f"from that region's seasonal normal) {FORECAST_HORIZON_MONTHS} month ahead, from the "
            f"previous {SEQUENCE_LENGTH} months of rainfall, temperature and ERA5 soil water (0-7cm and 7-28cm)."
        ),
        "note": (
            "Trained on real Sentinel-2 NDVI + ERA5 reanalysis for 18 Turkish regions, "
            "2018-01 to 2026-07 (1789 region-months). Inputs and target are both real "
            "measurements -- unlike earlier Phase 4 models, whose target was a formula "
            "computed from their own inputs. Splits are temporal, never random: adjacent "
            "samples share overlapping input windows, so a shuffled split leaks. Anomalies "
            f"use a climatology fitted only to months before {CLIMATOLOGY_REFERENCE_END}, so no "
            "validation or test month helps define the baseline it is judged against. "
            "The root zone was chosen over the 0-7cm surface layer on the validation year "
            "(experiments/root_zone_target.py): it carries more memory, so skill vs climatology "
            "roughly doubles and some remains at 2 months, while skill vs persistence is lower "
            "because persistence itself is a stronger baseline for a slower variable."
        ),
        "features": names,
        "sequenceLength": SEQUENCE_LENGTH,
        "horizonMonths": FORECAST_HORIZON_MONTHS,
        "climatologyReferenceEnd": CLIMATOLOGY_REFERENCE_END,
        "numSamples": int(len(y)),
        "numTrainSamples": int(splits["train"].sum()),
        "numValidationSamples": int(splits["validation"].sum()),
        "numTestSamples": int(test.sum()),
        "numRegions": int(data.meta.region_id.nunique()),
        "params": PARAMS,
        "bestIteration": int(booster.best_iteration),
        "rounds": list(range(1, len(evals_result["train"]["mae"]) + 1)),
        "trainLoss": evals_result["train"]["mae"],
        "validationLoss": evals_result["validation"]["mae"],
        "test": test_scores,
        "crossValidation": {
            "scheme": "expanding-window (time series)",
            "folds": fold_rows,
            "meanR2VsClimatology": mean_clim,
            "meanR2VsPersistence": mean_pers,
        },
        "featureImportance": booster.get_score(importance_type="gain"),
        "shapTopFeatures": [{"feature": n, "meanAbsShap": float(v)} for n, v in ranked[:15]],
        "shapByLag": {k: float(v) for k, v in by_lag.items()},
    }

    (ARTIFACTS_DIR / "xgb-training-run.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    booster.save_model(str(ARTIFACTS_DIR / "xgb-model.json"))
    print(f"\nWrote {ARTIFACTS_DIR / 'xgb-training-run.json'} and xgb-model.json")


if __name__ == "__main__":
    main()
