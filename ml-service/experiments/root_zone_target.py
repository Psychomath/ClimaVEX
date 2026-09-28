"""Which soil-moisture target should the drought forecast predict?

The deployed model forecasts layer 1 (0-7cm) as clamped `soil_moisture_pct`.
Its skill against climatology is small (+0.10 on test), and the reason is
physical: 0-7cm answers to next month's rain, which no past weather predicts.
This compares it against targets built from raw ERA5 soil water
(ingest/era5_soil_layers.py) that should carry more memory:

  A  current   z of layer-1 pct (clamped at the 0.10 m3/m3 wilting point)
  B  raw_top   z of raw layer-1 m3/m3 -- same layer, no clamp
  C  root      z of layer 2 (7-28cm), inputs: layers 1+2
  D  root_deep z of layer 2 (7-28cm), inputs: layers 1+2+3

RULES, fixed before any number was seen:
  - Identical rows, splits, XGBoost params and early stopping as train_xgb.py.
    Every candidate is windowed from the same panel rows, so all see the same
    samples.
  - Selection uses the VALIDATION year only (2024-08..2025-07): highest
    r2VsClimatology, provided r2VsPersistence is also positive.
  - The TEST year is scored once, for the selected candidate and the current
    one, after selection.

WHAT A WIN MEANS. B-D predict a different quantity than A. A higher score for
the root zone means the root zone is more predictable a month ahead -- which
is also the layer crops draw on -- not that the same quantity got predicted
better. Report it that way.

Run (from ml-service/): python -m experiments.root_zone_target
"""

from __future__ import annotations

import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json

import numpy as np
import pandas as pd
import xgboost as xgb

from dataset import (
    CLIMATOLOGY_REFERENCE_END,
    GROWING_BASE_TEMP_C,
    HISTORY_DIR,
    MIN_SIGMA,
    SEQUENCE_LENGTH,
    build_panel,
    skill_scores,
    temporal_split,
)
from train_xgb import fit

# Same guard as MIN_SIGMA["soil"] (2.0 points on the 0.10-0.40 m3/m3 flat scale),
# expressed in m3/m3 -- not a new tuned value.
MIN_SIGMA_M3M3 = MIN_SIGMA["soil"] / 100 * 0.30

WEATHER = ["rainfall_mm", "temperature_c", "z_rain", "z_temp"]
CANDIDATES = {
    "A_current": {"target": "z_soil", "soil": ["soil_moisture_pct", "z_soil"], "mean_of": "soil_moisture_pct"},
    "B_raw_top": {"target": "z_sw1", "soil": ["swvl1", "z_sw1"], "mean_of": "swvl1"},
    "C_root": {"target": "z_sw2", "soil": ["swvl1", "z_sw1", "swvl2", "z_sw2"], "mean_of": "swvl2"},
    "D_root_deep": {
        "target": "z_sw2",
        "soil": ["swvl1", "z_sw1", "swvl2", "z_sw2", "swvl3", "z_sw3"],
        "mean_of": "swvl2",
    },
}


def load_panel_with_layers() -> pd.DataFrame:
    panel = build_panel()
    layers = json.loads((HISTORY_DIR / "era5_soil_layers.json").read_text(encoding="utf-8"))
    rows = [{"region_id": rid, **r} for rid, recs in layers.items() for r in recs]
    panel = panel.merge(pd.DataFrame(rows), on=["region_id", "year", "month"], how="left")
    if panel[["swvl1", "swvl2", "swvl3"]].isna().any().any():
        raise SystemExit("Soil-layer history does not cover every panel row.")

    # Anomalies exactly as dataset.add_anomalies does them: per region and
    # calendar month, climatology from months before the reference end only.
    reference = panel[panel["date"] < CLIMATOLOGY_REFERENCE_END]
    for layer in ["swvl1", "swvl2", "swvl3"]:
        stats = reference.groupby(["region_id", "month"])[layer].agg(["mean", lambda s: s.std(ddof=0)])
        stats.columns = ["mean", "sigma"]
        merged = panel.merge(stats, left_on=["region_id", "month"], right_index=True, how="left")
        panel[f"z_sw{layer[-1]}"] = (
            (merged[layer] - merged["mean"]) / merged["sigma"].clip(lower=MIN_SIGMA_M3M3)
        ).to_numpy()
    return panel


def windows(panel: pd.DataFrame, spec: dict, horizon: int = 1):
    """Mirror of dataset.build_forecast_dataset's windowing, with the soil
    columns and target swapped per candidate."""
    seq_cols = WEATHER + spec["soil"]
    X, y, persistence, dates = [], [], [], []
    for _, g in panel.groupby("region_id"):
        g = g.sort_values(["year", "month"]).reset_index(drop=True)
        idx = (g["year"] * 12 + g["month"]).to_numpy()
        seq = g[seq_cols].to_numpy(dtype=np.float64)
        target = g[spec["target"]].to_numpy(dtype=np.float64)
        rain, temp = g["rainfall_mm"].to_numpy(), g["temperature_c"].to_numpy()
        soil_mean = g[spec["mean_of"]].to_numpy()
        for end in range(SEQUENCE_LENGTH - 1, len(g) - horizon):
            start = end - SEQUENCE_LENGTH + 1
            if idx[end + horizon] - idx[start] != SEQUENCE_LENGTH - 1 + horizon:
                continue
            t = g.iloc[end + horizon]
            recent, full = slice(max(start, end - 2), end + 1), slice(start, end + 1)
            X.append(
                list(seq[full].ravel())
                + [
                    t["structural_exposure"],
                    np.sin(2 * np.pi * t["month"] / 12),
                    np.cos(2 * np.pi * t["month"] / 12),
                    rain[recent].sum(),
                    rain[full].sum(),
                    np.maximum(temp[recent] - GROWING_BASE_TEMP_C, 0).sum(),
                    soil_mean[recent].mean(),
                    soil_mean[full].mean(),
                ]
            )
            y.append(target[end + horizon])
            persistence.append(target[end])
            dates.append(t["date"])
    names = [f"f{i}" for i in range(len(X[0]))]
    return np.asarray(X), np.asarray(y), np.asarray(persistence), pd.DataFrame({"date": dates}), names


def run(panel: pd.DataFrame, spec: dict, horizon: int = 1):
    X, y, p, meta, names = windows(panel, spec, horizon)
    s = temporal_split(meta)
    booster = fit(X[s["train"]], y[s["train"]], X[s["validation"]], y[s["validation"]], names)

    def score(split):
        pred = booster.predict(xgb.DMatrix(X[s[split]], feature_names=names))
        return skill_scores(pred, y[s[split]], p[s[split]])

    return len(y), score, y[s["train"]]


def fmt(sc: dict) -> str:
    return (
        f"vs clim {sc['r2VsClimatology']:+.3f}  vs persist {sc['r2VsPersistence']:+.3f}  "
        f"corr {sc['correlation']:+.3f}"
    )


def main() -> None:
    panel = load_panel_with_layers()
    print(f"Panel {len(panel)} region-months; raw-layer sigma floor {MIN_SIGMA_M3M3:.4f} m3/m3\n")

    print("Lag-1 autocorrelation of each target (memory a 1-month forecast can use):")
    for key in ["z_soil", "z_sw1", "z_sw2", "z_sw3"]:
        g = panel.sort_values(["region_id", "date"]).groupby("region_id")[key]
        ac = pd.concat([panel.sort_values(["region_id", "date"])[key], g.shift(1)], axis=1).dropna().corr().iloc[0, 1]
        print(f"  {key:7s} {ac:+.3f}")

    print("\n=== VALIDATION (2024-08..2025-07), selection happens here ===")
    results = {}
    for name, spec in CANDIDATES.items():
        n, score, _ = run(panel, spec)
        results[name] = (spec, score)
        print(f"  {name:12s} n={n}  {fmt(score('validation'))}")

    eligible = {k: v for k, v in results.items() if v[1]("validation")["r2VsPersistence"] > 0}
    chosen = max(eligible, key=lambda k: eligible[k][1]("validation")["r2VsClimatology"])
    print(f"\nSelected by the fixed rule: {chosen}")

    print("\n=== TEST (2025-08..2026-07), scored once ===")
    for name in dict.fromkeys(["A_current", chosen]):
        print(f"  {name:12s} {fmt(results[name][1]('test'))}")

    print("\n=== Does the selected target keep skill at 2 months? (test) ===")
    _, score2, _ = run(panel, results[chosen][0], horizon=2)
    print(f"  {chosen:12s} +2 months  {fmt(score2('test'))}")


if __name__ == "__main__":
    main()
