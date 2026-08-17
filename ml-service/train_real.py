"""Trains the XGBoost risk classifier on REAL historical data (see
build_real_dataset.py), not the synthetic proof-of-concept in train.py.

Same model architecture and metric-logging shape as train.py, on purpose --
the only thing that should differ between the two is the data source. This
lets us compare "trained on real 114 samples" against "trained on synthetic
4000 samples" apples-to-apples later.

Class imbalance handling: computes per-class sample weights (inverse
frequency, the standard "balanced" scheme) so XGBoost penalizes mistakes on
rare classes more than mistakes on the dominant one. This helps for classes
that are UNDERrepresented -- it cannot help for a class with ZERO examples,
which is a real, separate problem this dataset has (see the printed warning
below). No weighting scheme invents data that was never collected.
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import StratifiedKFold, train_test_split

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"
FEATURES = ["drought_index", "flood_exposure", "soil_moisture_pct", "vegetation_index", "rainfall_mm", "temperature_c"]
NUM_CLASSES = 5


def load_dataset() -> pd.DataFrame:
    df = pd.read_csv(ARTIFACTS_DIR / "real_training_data.csv")
    return df


def compute_balanced_weights(y: np.ndarray, num_classes: int) -> np.ndarray:
    """weight[class] = total_samples / (num_classes_PRESENT * count_in_class)
    -- the standard 'balanced' scheme (same idea as sklearn's
    class_weight='balanced'), applied per-sample via XGBoost's DMatrix
    weight argument since XGBoost's own API doesn't have a class_weight
    param like sklearn's does."""
    counts = np.bincount(y, minlength=num_classes)
    present = counts > 0
    n_classes_present = present.sum()
    total = len(y)

    class_weight = np.zeros(num_classes)
    class_weight[present] = total / (n_classes_present * counts[present])
    return class_weight[y]


def cross_validate(X: np.ndarray, y: np.ndarray, params: dict, n_folds: int = 5) -> dict:
    """5-fold stratified cross-validation: trains 5 separate models, each
    holding out a different 1/5 of the data for validation, so every one of
    our 114 samples gets validated on exactly once across the 5 runs. The
    mean accuracy across folds is a far more trustworthy number than any
    single train/val split's accuracy -- it's not immune to our small-data
    problem (114 samples is still 114 samples), but it stops one unlucky or
    lucky split from deciding the headline number, which is what happened
    across our last three training attempts here."""
    skf = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=42)
    fold_accuracies = []

    for fold_idx, (train_idx, val_idx) in enumerate(skf.split(X, y), start=1):
        X_train_fold, X_val_fold = X[train_idx], X[val_idx]
        y_train_fold, y_val_fold = y[train_idx], y[val_idx]

        weights = compute_balanced_weights(y_train_fold, NUM_CLASSES)
        dtrain = xgb.DMatrix(X_train_fold, label=y_train_fold, weight=weights, feature_names=FEATURES)
        dval = xgb.DMatrix(X_val_fold, label=y_val_fold, feature_names=FEATURES)

        booster = xgb.train(
            params,
            dtrain,
            num_boost_round=100,
            evals=[(dval, "validation")],
            early_stopping_rounds=15,
            verbose_eval=False,
        )
        pred = np.argmax(booster.predict(dval), axis=1)
        acc = accuracy_score(y_val_fold, pred)
        fold_accuracies.append(acc)
        print(f"  fold {fold_idx}: {len(train_idx)} train / {len(val_idx)} val -> accuracy {acc:.3f}")

    return {
        "foldAccuracies": fold_accuracies,
        "meanAccuracy": float(np.mean(fold_accuracies)),
        "stdAccuracy": float(np.std(fold_accuracies)),
    }


def train() -> None:
    df = load_dataset()
    print(f"Loaded {len(df)} real samples")

    missing_classes = [lvl for lvl in range(1, 6) if (df["risk_level"] == lvl).sum() == 0]
    if missing_classes:
        print(
            f"\n⚠ WARNING: risk_level(s) {missing_classes} have ZERO examples in this "
            "dataset. Class weighting cannot fix this -- the model will never learn what "
            "these risk levels look like because it has never seen one. This is a real "
            "data-collection gap (need more regions, a longer time window, or a period "
            "that actually included an extreme event), not something to patch in code.\n"
        )

    X = df[FEATURES].values
    y = (df["risk_level"] - 1).values  # 0-indexed for XGBoost

    params = {
        "objective": "multi:softprob",
        "num_class": NUM_CLASSES,
        # XGBoost's native API early-stops on whichever eval_metric is LAST
        # in this list. merror (accuracy-based) was first here originally --
        # with a 23-sample validation set, each sample is worth ~4.3 points
        # of "accuracy," so it's a noisy, easily-fooled stopping signal (it
        # picked round 1 as "best" purely off a lucky argmax, while the
        # model's actual probability calibration, mlogloss, kept improving
        # for 15+ more rounds). mlogloss last -> that's what drives stopping now.
        "eval_metric": ["merror", "mlogloss"],
        "max_depth": 3,  # shallower than the synthetic run (4) -- less capacity to
        # memorize, appropriate for ~90 training rows vs. 3200 synthetic ones
        "eta": 0.1,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        # L2 regularization, raised above XGBoost's default (1) -- with only
        # ~90 training rows and 6 features, an under-regularized tree model
        # has plenty of room to memorize noise rather than learn signal.
        "reg_lambda": 3.0,
        "min_child_weight": 3,  # requires more samples per leaf before splitting further
        "seed": 42,
    }

    print("\n=== 5-fold cross-validation (the trustworthy number) ===")
    cv_results = cross_validate(X, y, params, n_folds=5)
    print(
        f"  Mean accuracy across 5 folds: {cv_results['meanAccuracy']:.3f} "
        f"(+/- {cv_results['stdAccuracy']:.3f})"
    )
    print(
        "  That +/- spread is itself informative -- it's how much the accuracy "
        "estimate moves around just from which 23 samples happened to be held out."
    )

    print("\n=== Single train/val split (for the loss/accuracy curve visualization only) ===")
    # Every class present now has >=19 samples (noise removed the one class
    # that had exactly 1), so stratification -- keeping each split's class
    # balance representative of the whole dataset -- is safe to use here,
    # unlike the very first version of this script.
    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    print(f"Train: {len(y_train)} samples, Validation: {len(y_val)} samples")

    train_weights = compute_balanced_weights(y_train, NUM_CLASSES)

    dtrain = xgb.DMatrix(X_train, label=y_train, weight=train_weights, feature_names=FEATURES)
    dval = xgb.DMatrix(X_val, label=y_val, feature_names=FEATURES)

    evals_result: dict = {}
    booster = xgb.train(
        params,
        dtrain,
        num_boost_round=100,
        evals=[(dtrain, "train"), (dval, "validation")],
        evals_result=evals_result,
        early_stopping_rounds=15,
        verbose_eval=False,
    )

    val_pred = np.argmax(booster.predict(dval), axis=1)
    final_accuracy = accuracy_score(y_val, val_pred)
    report = classification_report(y_val, val_pred, output_dict=True, zero_division=0)

    train_mlogloss = evals_result["train"]["mlogloss"]
    val_mlogloss = evals_result["validation"]["mlogloss"]
    train_merror = evals_result["train"]["merror"]
    val_merror = evals_result["validation"]["merror"]

    metrics = {
        "trainedAt": datetime.now(timezone.utc).isoformat(),
        "status": "REAL_DATA",
        "note": (
            "Trained on REAL historical Sentinel-2 + ERA5 data (114 monthly samples, "
            "6 regions, Jan 2025-Jul 2026), not synthetic data. Risk LABELS are still "
            "formula-derived (see build_real_dataset.py) since real historical loan/loss "
            "outcomes aren't available -- features are real, labels are engineered from "
            f"real features. Missing risk_level classes in this dataset: {missing_classes or 'none'}."
        ),
        "features": FEATURES,
        "numSamples": int(len(y)),
        "numTrainSamples": int(len(y_train)),
        "numValidationSamples": int(len(y_val)),
        "params": {k: v for k, v in params.items() if k != "eval_metric"},
        "bestIteration": int(booster.best_iteration),
        "rounds": list(range(1, len(train_mlogloss) + 1)),
        "trainLoss": train_mlogloss,
        "validationLoss": val_mlogloss,
        "trainAccuracy": [1 - e for e in train_merror],
        "validationAccuracy": [1 - e for e in val_merror],
        "finalValidationAccuracy": float(final_accuracy),
        "crossValidation": cv_results,
        "classificationReport": report,
        "featureImportance": booster.get_score(importance_type="gain"),
        "missingClasses": missing_classes,
    }

    metrics_path = ARTIFACTS_DIR / "real-training-run.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    model_path = ARTIFACTS_DIR / "real-model.json"
    booster.save_model(str(model_path))

    print(f"\nBest iteration: {booster.best_iteration}")
    print(f"Final validation accuracy: {final_accuracy:.4f}")
    print("\nPer-class results on validation set:")
    for cls_str, stats in report.items():
        if cls_str.isdigit():
            level = int(cls_str) + 1
            print(
                f"  risk_level={level}: precision={stats['precision']:.2f} "
                f"recall={stats['recall']:.2f} support={int(stats['support'])}"
            )
    print(f"\nMetrics written to {metrics_path}")
    print(f"Model written to {model_path}")


if __name__ == "__main__":
    train()
