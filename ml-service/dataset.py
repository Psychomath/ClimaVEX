"""Turns the raw region-month history into a supervised learning problem.

This file replaces build_real_dataset.py's approach wholesale. Three things
were wrong with that version, all found by inspecting the data it produced
rather than by reading the code (2026-08-18):

1. THE LABEL COULD NOT REACH TWO OF ITS FIVE CLASSES. The old score was
   0.38*drought + 0.27*flood + 0.20*(100-soil) + 0.15*(100-ndvi*100), with
   drought_index defined as 100-soil. Reaching risk_level 5 (score > 90) then
   required soil moisture near zero AND heavy rainfall in the same month --
   physically contradictory, since rain wets the soil layer ERA5 measures.
   PLAN.md recorded the missing classes as a data-collection gap that more
   regions or a longer window would fill. That diagnosis was wrong: no amount
   of real data can produce an observation that the label arithmetic forbids.

2. IT DOUBLE-COUNTED SOIL MOISTURE. drought_index *was* 100-soil, and the
   formula then added 0.20*(100-soil) on top, so a single variable carried
   58% of the label -- 37 of the ~52 average score points. Rainfall carried
   2.5 points.

3. THE LABEL WAS A FUNCTION OF THE MODEL'S OWN INPUTS. Predicting it was
   arithmetic recovery, not forecasting, which is why the first run scored
   100%. That was patched by adding N(0,6) noise to the label -- which lowers
   the score without making the task meaningful: the model still learns the
   formula, it just can't learn the noise.

What this file does instead:

  a) ANOMALIES, NOT ABSOLUTES. Each region-month is scored against that
     region's own climatology for that calendar month, computed across the
     2018-2026 window (this is why the multi-year backfill was a prerequisite,
     not merely "more rows"). 40mm of rain in July is a flood signal in Konya
     and a drought signal in Rize; only an anomaly can express that. This is
     the standard construction behind operational drought indices -- SPI for
     precipitation, and Kogan's VCI/TCI for vegetation and temperature
     condition. We use gaussian standardized anomalies rather than SPI's
     gamma fit: with 8-9 samples per calendar month, fitting a two-parameter
     gamma per region-month would be estimating shape from a handful of
     points. Documented approximation, same shape of idea.

  b) HAZARDS COMBINE BY DOMINANCE, NOT BY AVERAGING. Drought and flood are
     mutually exclusive within a month, so any weighted sum of them is capped
     below its own maximum -- that is the root cause of problem (1) above.
     Real multi-hazard indices take the driving hazard and let the others
     modulate it, in a form that leaves the maximum reachable:
         anomaly = worst + (100 - worst) * (0.25 * second / 100)

  c) STRUCTURAL + ANOMALY. A region's standing exposure (Konya in July is a
     dry place regardless of this year) is separated from this month's
     deviation. Without the structural term a perfectly normal month in a
     semi-arid basin would score zero risk, which is wrong.
         risk_score = 0.40 * structural + 0.60 * anomaly

TWO SEPARATE OUTPUTS COME OUT OF THIS FILE, and conflating them is the mistake
this whole rewrite exists to avoid:

  THE RISK INDEX (build_panel) is a MEASUREMENT, not a prediction. It scores
  the month it is given, from that month's own observations. No model is
  involved, so it needs no accuracy metric and cannot overfit -- it is
  arithmetic over satellite and reanalysis data, and it is what the dashboard
  displays.

  THE FORECAST (build_forecast_dataset) is a PREDICTION: six observed months in,
  next month's soil-moisture anomaly out. That target was chosen by measurement
  -- see ForecastDataset's docstring for the two more obvious tasks that were
  built first and abandoned for having no skill.

WHAT IS STILL ENGINEERED, STATED PLAINLY: the risk index is a formula over real
measurements, not an observed outcome. Real supervision would be historical
yield losses, insurance claims, or loan defaults per region-month, which this
project does not have. Nothing here is validated against financial loss, and
no number produced by this file should be described as predicting one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"
HISTORY_DIR = ARTIFACTS_DIR / "history"

# Per-timestep observations fed to the models. Kept identical between the
# XGBoost and LSTM paths so the two are a fair comparison: same information,
# different model class.
SEQUENCE_FEATURES = [
    "rainfall_mm",
    "temperature_c",
    "soil_moisture_pct",
    "vegetation_index",
    "z_rain",
    "z_soil",
    "z_temp",
    "z_ndvi",
]

# Context that doesn't vary within a sequence.
STATIC_FEATURES = [
    "structural_exposure",  # the region's standing climatic exposure for the target month
    "target_month_sin",  # seasonality, encoded cyclically so Dec(12) and Jan(1) are adjacent
    "target_month_cos",
]

SEQUENCE_LENGTH = 6  # months of history used to predict the next month
NUM_CLASSES = 5

# --- The vegetation-response task -------------------------------------------
# Weather observations only. NDVI is deliberately absent: the model predicts
# vegetation condition FROM weather, so feeding it vegetation would hand it the
# answer.
WEATHER_FEATURES = [
    "rainfall_mm",
    "temperature_c",
    "soil_moisture_pct",
    "z_rain",
    "z_temp",
    "z_soil",
]

# Accumulated quantities. Vegetation integrates water and heat over a season
# rather than responding to any single month, so these are the agronomically
# meaningful aggregates -- and a flattened per-month feature vector cannot
# represent a sum without spending capacity learning to add.
CUMULATIVE_FEATURES = [
    "structural_exposure",
    "target_month_sin",
    "target_month_cos",
    "rain_3mo_total_mm",
    "rain_6mo_total_mm",
    "growing_degree_months",  # sum of max(temp - 10C, 0) over 3 months
    "soil_3mo_mean_pct",
    "soil_6mo_mean_pct",
]

# Base temperature for growing-degree accumulation. 10C is the conventional
# threshold for warm-season crops (cotton, maize) and a reasonable single
# value for a mixed Turkish portfolio; wheat would properly use ~0-5C.
GROWING_BASE_TEMP_C = 10.0

# The forecast target: ROOT-ZONE soil-moisture anomaly (ERA5 layer 2, 7-28cm,
# raw m3/m3). See ForecastDataset's docstring for the measurements that led
# here -- first away from "forecast the risk level", then (2026-09-28) from
# the 0-7cm surface layer to the root zone (experiments/root_zone_target.py).
FORECAST_TARGET = "z_sw2"
FORECAST_HORIZON_MONTHS = 1

# Per-month inputs to the drought forecast. Separate from WEATHER_FEATURES,
# which experiments/forecast_skill.py still uses to reproduce the tasks that
# were rejected. Soil enters as raw volumetric water (m3/m3) for both the
# surface layer and the root zone -- no wilting-point rescale, so no clamp.
FORECAST_FEATURES = [
    "rainfall_mm",
    "temperature_c",
    "z_rain",
    "z_temp",
    "swvl1",
    "z_sw1",
    "swvl2",
    "z_sw2",
]
FORECAST_STATICS = [
    "structural_exposure",
    "target_month_sin",
    "target_month_cos",
    "rain_3mo_total_mm",
    "rain_6mo_total_mm",
    "growing_degree_months",
    "root_soil_3mo_mean_m3m3",
    "root_soil_6mo_mean_m3m3",
]

# Climatology reference period: every anomaly is measured against months
# BEFORE this date. Set to the training cutoff so no validation or test month
# contributes to the baseline it is later judged against. See add_anomalies.
CLIMATOLOGY_REFERENCE_END = "2024-08-01"

# A month must be this wet in absolute terms before an anomaly counts as flood
# risk. A +2 sigma month in Konya can still be 25mm of rain, which is a wet
# month there and not a flood anywhere. Roughly the point at which Turkish
# monthly totals start producing real runoff events.
FLOOD_MAGNITUDE_REFERENCE_MM = 150.0

# Guards a division by a near-zero climatological standard deviation, which
# happens for months that are reliably bone dry every single year (Konya in
# August). Without it, a 2mm month against a 0.1mm sigma becomes a +19 sigma
# "extreme flood" -- a real artifact this floor was added to kill.
MIN_SIGMA = {"rain": 8.0, "soil": 2.0, "temp": 0.5, "ndvi": 0.015}
# The same 2.0-point soil guard expressed in raw m3/m3 (2% of the 0.10-0.40
# flat scale), for the raw ERA5 soil layers -- not a separately tuned value.
MIN_SIGMA["sw1"] = MIN_SIGMA["sw2"] = MIN_SIGMA["soil"] / 100 * 0.30


@dataclass(frozen=True)
class Dataset:
    """Model-ready arrays plus the panel they came from (kept for auditing and
    for the historical-event backtest, which needs to look rows up by date)."""

    sequences: np.ndarray  # (n_samples, SEQUENCE_LENGTH, len(SEQUENCE_FEATURES))
    statics: np.ndarray  # (n_samples, len(STATIC_FEATURES))
    labels: np.ndarray  # (n_samples,) 0-indexed risk level
    meta: pd.DataFrame  # region_id / year / month / risk_score of the TARGET month
    panel: pd.DataFrame  # every region-month with its indices, pre-windowing

    @property
    def flat(self) -> np.ndarray:
        """Sequences flattened for models without a time axis (XGBoost). The
        column order is (lag, feature) so flat_feature_names lines up."""
        return np.concatenate([self.sequences.reshape(len(self.sequences), -1), self.statics], axis=1)

    @property
    def flat_feature_names(self) -> list[str]:
        names = []
        for lag in range(SEQUENCE_LENGTH, 0, -1):
            # t_minus_1 is the most recent observed month, t_minus_6 the oldest.
            names += [f"{feature}__t_minus_{lag}" for feature in SEQUENCE_FEATURES]
        return names + STATIC_FEATURES


def risk_level_from_score(score: float) -> int:
    """Mirrors src/lib/risk.ts's riskLevelFromScore thresholds exactly."""
    if score <= 15:
        return 1
    if score <= 35:
        return 2
    if score <= 70:
        return 3
    if score <= 90:
        return 4
    return 5


def load_panel() -> pd.DataFrame:
    """Joins the two history files into one region-month panel. Months present
    in only one source are dropped rather than interpolated -- a month with no
    usable satellite pass is genuinely unobserved, and filling it would inject
    invented vegetation readings into a training set."""
    ndvi_history = json.loads((HISTORY_DIR / "sentinel2_ndvi.json").read_text(encoding="utf-8"))
    weather_history = json.loads((HISTORY_DIR / "era5_monthly.json").read_text(encoding="utf-8"))
    # Raw ERA5 soil water per layer (ingest/era5_soil_layers.py) -- the drought
    # forecast's target and soil inputs. Same product and boxes as era5_monthly.
    layer_history = json.loads((HISTORY_DIR / "era5_soil_layers.json").read_text(encoding="utf-8"))

    rows = []
    for region_id, ndvi_months in ndvi_history.items():
        weather_by_month = {(w["year"], w["month"]): w for w in weather_history.get(region_id, [])}
        layers_by_month = {(s["year"], s["month"]): s for s in layer_history.get(region_id, [])}
        for entry in ndvi_months:
            weather = weather_by_month.get((entry["year"], entry["month"]))
            layers = layers_by_month.get((entry["year"], entry["month"]))
            if weather is None or layers is None:
                continue
            rows.append(
                {
                    "region_id": region_id,
                    "year": entry["year"],
                    "month": entry["month"],
                    "vegetation_index": entry["ndvi"],
                    "rainfall_mm": weather["rainfallMm"],
                    "temperature_c": weather["temperatureC"],
                    "soil_moisture_pct": weather["soilMoisturePct"],
                    "swvl1": layers["swvl1"],
                    "swvl2": layers["swvl2"],
                }
            )

    panel = pd.DataFrame(rows)
    panel["date"] = pd.to_datetime(dict(year=panel.year, month=panel.month, day=1))
    return panel.sort_values(["region_id", "date"]).reset_index(drop=True)


def add_anomalies(panel: pd.DataFrame, reference_end: str = CLIMATOLOGY_REFERENCE_END) -> pd.DataFrame:
    """Standardized anomaly per (region, calendar month): how unusual is this
    value for this place at this time of year?

    Grouping by calendar month is what removes the seasonal cycle. Comparing a
    January soil-moisture reading against a region's all-months average would
    just rediscover that winters are wet -- an anomaly has to be measured
    against like-for-like months to mean anything.

    The climatology is estimated ONLY from months before `reference_end`, then
    applied to every row. The first version of this function averaged over the
    whole panel, which quietly leaks: the mean and sigma used to standardize a
    2026 observation were computed partly FROM 2026 observations, so a test-set
    row helped define its own baseline. The effect is small per row and
    completely invisible in the accuracy numbers, which is exactly what makes
    it worth being strict about.

    Fixing it this way is also what operational practice does: WMO climate
    normals are a fixed 30-year reference period, not a moving average that
    silently absorbs the year being assessed. Anomalies in later years are then
    free to show a trend, which is a feature -- a warming signal should show up
    as increasingly positive z_temp, not be normalized away.
    """
    panel = panel.copy()
    reference = panel[panel["date"] < reference_end]
    if reference.empty:
        raise ValueError(f"No rows before climatology reference_end={reference_end}")

    for column, key in [
        ("rainfall_mm", "rain"),
        ("soil_moisture_pct", "soil"),
        ("temperature_c", "temp"),
        ("vegetation_index", "ndvi"),
        ("swvl1", "sw1"),
        ("swvl2", "sw2"),
    ]:
        # ddof=0: we are describing the observed reference window, not
        # inferring a population sigma from a sample of 6.
        stats = reference.groupby(["region_id", "month"])[column].agg(["mean", lambda s: s.std(ddof=0)])
        stats.columns = ["mean", "sigma"]
        merged = panel.merge(stats, left_on=["region_id", "month"], right_index=True, how="left")
        sigma = merged["sigma"].clip(lower=MIN_SIGMA[key])
        panel[f"climatology_{key}"] = merged["mean"].to_numpy()
        panel[f"z_{key}"] = ((merged[column] - merged["mean"]) / sigma).to_numpy()

    return panel


def climatology_stats(reference_end: str = CLIMATOLOGY_REFERENCE_END) -> pd.DataFrame:
    """The (mean, sigma) per region and calendar month that anomalies are
    measured against, with the same reference period and sigma floors
    add_anomalies applies.

    Exposed because the scenario layer needs the SIGMAS, not just the means: a
    CMIP6 temperature delta only becomes a change in risk once expressed in
    units of that region-month's own variability. Recomputing them there would
    risk the two drifting apart.
    """
    raw = load_panel()
    reference = raw[raw["date"] < reference_end]

    frames = []
    for column, key in [
        ("rainfall_mm", "rain"),
        ("soil_moisture_pct", "soil"),
        ("temperature_c", "temp"),
        ("vegetation_index", "ndvi"),
    ]:
        stats = reference.groupby(["region_id", "month"])[column].agg(["mean", lambda s: s.std(ddof=0)])
        stats.columns = [f"mean_{key}", f"sigma_{key}"]
        stats[f"sigma_{key}"] = stats[f"sigma_{key}"].clip(lower=MIN_SIGMA[key])
        frames.append(stats)

    return pd.concat(frames, axis=1).reset_index()


def add_structural_exposure(panel: pd.DataFrame) -> pd.DataFrame:
    """A region-month's standing exposure, independent of any given year:
    where does "Konya in July" sit against all 18 regions x 12 months on
    dryness and heat? Percentile-ranked across every region-month cell, so
    it's a relative statement about this portfolio, which is what a lender
    comparing regions actually wants.
    """
    panel = panel.copy()
    climate_cells = (
        panel.groupby(["region_id", "month"])[["climatology_soil", "climatology_rain", "climatology_temp"]]
        .first()
        .reset_index()
    )

    dryness = (
        0.45 * (1 - climate_cells["climatology_soil"].rank(pct=True))
        + 0.30 * (1 - climate_cells["climatology_rain"].rank(pct=True))
        + 0.25 * climate_cells["climatology_temp"].rank(pct=True)
    )
    climate_cells["structural_exposure"] = (dryness.rank(pct=True) * 100).round(2)

    return panel.merge(
        climate_cells[["region_id", "month", "structural_exposure"]],
        on=["region_id", "month"],
        how="left",
    )


def _one_sided(z: np.ndarray) -> np.ndarray:
    """Maps a z-score to 0-100, but only on the upper tail: a normal month is
    0, +1 sigma is ~68, +2 sigma is ~95. Two-sided would put a perfectly
    average month at 50, which would make "nothing unusual is happening" the
    single largest contributor to a hazard score."""
    return np.clip(2 * (norm.cdf(z) - 0.5), 0, 1) * 100


def add_hazards(panel: pd.DataFrame) -> pd.DataFrame:
    panel = panel.copy()

    # Moisture deficit: dry soil, missing rain, and stressed vegetation all
    # point the same way. NDVI is weighted least -- it's the slowest to
    # respond and the most confounded by crop calendar and land cover.
    z_dry = -(0.45 * panel["z_soil"] + 0.35 * panel["z_rain"] + 0.20 * panel["z_ndvi"])
    panel["drought_index"] = _one_sided(z_dry.to_numpy())

    # Excess rain, gated by absolute volume so a statistically wet month in an
    # arid basin isn't reported as a flood.
    magnitude_gate = np.minimum(1.0, panel["rainfall_mm"] / FLOOD_MAGNITUDE_REFERENCE_MM)
    panel["flood_exposure"] = _one_sided(panel["z_rain"].to_numpy()) * magnitude_gate

    panel["heat_stress"] = _one_sided(panel["z_temp"].to_numpy())

    # Sub-scores for the app's RiskScore rows (src/lib/types.ts RiskSubScores).
    # Both are "higher = worse", matching the dashboard's convention.
    panel["soil_deficit"] = (100 - panel["soil_moisture_pct"]).clip(0, 100)
    # Yield proxy: how far below normal this region's vegetation is. NDVI
    # anomalies are noisy at this sampling (see ForecastDataset), so this is a
    # reasonable dashboard indicator and NOT something to underwrite against.
    panel["vegetation_stress"] = _one_sided(-panel["z_ndvi"].to_numpy())

    hazards = panel[["drought_index", "flood_exposure", "heat_stress"]].to_numpy()
    ordered = np.sort(hazards, axis=1)
    worst, second = ordered[:, -1], ordered[:, -2]

    # Dominance, not averaging -- see module docstring (c). The escalation term
    # is written to leave the maximum intact: a co-occurring second hazard
    # closes part of the remaining gap to 100 rather than being averaged in.
    #
    # The obvious form, 0.8*worst + 0.2*second, was tried first and is subtly
    # broken in exactly the way this module criticizes: a single catastrophic
    # hazard with no second hazard caps at 80, so a pure once-in-a-decade
    # drought could never reach the top risk band on its own. It left
    # risk_level 5 with a single example in the whole panel. Preserving the max
    # is the difference between "rare" and "arithmetically unreachable."
    anomaly_component = worst + (100 - worst) * (0.25 * second / 100)

    panel["risk_score"] = np.clip(
        0.40 * panel["structural_exposure"] + 0.60 * anomaly_component, 0, 100
    ).round(2)
    panel["risk_level"] = panel["risk_score"].map(risk_level_from_score)
    return panel


def build_panel() -> pd.DataFrame:
    return add_hazards(add_structural_exposure(add_anomalies(load_panel())))


def build_dataset(panel: pd.DataFrame | None = None) -> Dataset:
    """Windows the panel into (6 months of observations -> next month's risk).

    Windows never span a gap: if a region is missing March, no window is
    emitted that would silently treat February and April as consecutive.
    """
    panel = build_panel() if panel is None else panel

    sequences, statics, labels, meta_rows = [], [], [], []

    for region_id, group in panel.groupby("region_id"):
        group = group.sort_values("date").reset_index(drop=True)
        observations = group[SEQUENCE_FEATURES].to_numpy(dtype=np.float32)

        for end in range(SEQUENCE_LENGTH, len(group)):
            window = group.iloc[end - SEQUENCE_LENGTH : end + 1]
            # 7 rows spanning exactly 6 month-steps, or there's a hole in it.
            months_spanned = (window["date"].iloc[-1].to_period("M") - window["date"].iloc[0].to_period("M")).n
            if months_spanned != SEQUENCE_LENGTH:
                continue

            target = group.iloc[end]
            sequences.append(observations[end - SEQUENCE_LENGTH : end])
            statics.append(
                [
                    target["structural_exposure"],
                    np.sin(2 * np.pi * target["month"] / 12),
                    np.cos(2 * np.pi * target["month"] / 12),
                ]
            )
            labels.append(int(target["risk_level"]) - 1)
            meta_rows.append(
                {
                    "region_id": region_id,
                    "year": int(target["year"]),
                    "month": int(target["month"]),
                    "date": target["date"],
                    "risk_score": float(target["risk_score"]),
                    "risk_level": int(target["risk_level"]),
                }
            )

    return Dataset(
        sequences=np.asarray(sequences, dtype=np.float32),
        statics=np.asarray(statics, dtype=np.float32),
        labels=np.asarray(labels, dtype=np.int64),
        meta=pd.DataFrame(meta_rows).reset_index(drop=True),
        panel=panel,
    )


@dataclass(frozen=True)
class ForecastDataset:
    """One-month-ahead soil-moisture anomaly forecast -- agricultural drought
    early warning.

    WHY THIS TARGET, AND NOT THE OBVIOUS ONES. Three candidate tasks were
    built and measured on identical leak-free temporal holdouts before this one
    was chosen (experiments/forecast_skill.py reproduces all of it):

      - Forecast next month's RISK LEVEL: no skill. Regression MAE 16.40 vs
        16.39 for predicting the training mean. The risk index is dominated at
        its extremes by heat and rainfall anomalies, and those are physically
        unpredictable a month out -- lag-1 autocorrelation +0.09 and +0.05, i.e.
        very nearly white noise. This is the deterministic-weather
        predictability limit, not a tuning failure, and no model or feature set
        recovers it.
      - Nowcast NDVI from concurrent weather: no skill over climatology
        (R^2 -0.05). Monthly NDVI anomalies are largely measurement noise here
        -- lag-1 autocorrelation +0.16, where a real vegetation anomaly would
        persist across months. Small sample boxes, cloud contamination and a
        varying number of usable scenes per month dominate the signal.
      - Forecast next month's SOIL MOISTURE ANOMALY: real skill. Soil moisture
        is the one variable in this dataset with genuine physical memory
        (lag-1 autocorrelation +0.32), because soil integrates water over weeks
        rather than reflecting a single day's weather.

    So this is the task, and the honest statement of what it is: agricultural
    drought builds slowly and is therefore forecastable, while heat waves and
    rainfall are not.

    WHICH LAYER (2026-09-28, experiments/root_zone_target.py). The first
    version forecast the 0-7cm surface layer, which answers to next month's
    rain and so carries little memory (+0.31): test skill vs climatology only
    +0.10, and none left at 2 months. The ROOT ZONE (ERA5 layer 2, 7-28cm) is
    where crops draw water and integrates it over longer (+0.52). Chosen on
    the validation year by a rule fixed beforehand, then scored once on test:
    vs climatology +0.22, correlation +0.46, and still +0.07 at 2 months. Its
    skill vs persistence is lower (+0.27 vs +0.40) because persistence is
    itself a much better forecast for a slower variable -- the model still
    beats it. Soil enters as raw m3/m3, so the 0.10 wilting-point clamp that
    zeroed 7% of surface readings no longer touches the target.

    Both baselines are carried through the whole pipeline because beating only
    one of them proves nothing: CLIMATOLOGY (predict the seasonal normal) and
    PERSISTENCE (predict that this month's anomaly continues). Persistence is
    the harder baseline for a variable with memory, and is the one an
    "obviously it just predicts the last value" objection points at.
    """

    sequences: np.ndarray  # (n, SEQUENCE_LENGTH, len(FORECAST_FEATURES))
    statics: np.ndarray  # (n, len(FORECAST_STATICS))
    targets: np.ndarray  # (n,) FORECAST_TARGET at the target month
    persistence: np.ndarray  # (n,) FORECAST_TARGET at the last OBSERVED month
    meta: pd.DataFrame
    panel: pd.DataFrame

    @property
    def flat(self) -> np.ndarray:
        return np.concatenate([self.sequences.reshape(len(self.sequences), -1), self.statics], axis=1)

    @property
    def flat_feature_names(self) -> list[str]:
        names = []
        for lag in range(SEQUENCE_LENGTH, 0, -1):
            # t_minus_1 is the most recent OBSERVED month; the target month
            # itself is never in the features.
            names += [f"{feature}__t_minus_{lag}" for feature in FORECAST_FEATURES]
        return names + FORECAST_STATICS


def build_forecast_dataset(
    panel: pd.DataFrame | None = None,
    target: str = FORECAST_TARGET,
    horizon: int = FORECAST_HORIZON_MONTHS,
) -> ForecastDataset:
    """Windows the panel into (6 observed months -> the anomaly `horizon`
    months later). Windows never span a gap in the record: a missing month
    ends the window rather than being silently bridged."""
    panel = build_panel() if panel is None else panel
    panel = panel.copy()
    panel["month_index"] = panel["year"] * 12 + panel["month"]

    sequences, statics, targets, persistence, meta_rows = [], [], [], [], []

    for region_id, group in panel.groupby("region_id"):
        group = group.sort_values("month_index").reset_index(drop=True)
        weather = group[FORECAST_FEATURES].to_numpy(dtype=np.float32)
        month_index = group["month_index"].to_numpy()
        values = group[target].to_numpy(dtype=np.float64)
        rain = group["rainfall_mm"].to_numpy()
        temp = group["temperature_c"].to_numpy()
        soil = group["swvl2"].to_numpy()  # root zone, the forecast target's layer

        for end in range(SEQUENCE_LENGTH - 1, len(group) - horizon):
            start = end - SEQUENCE_LENGTH + 1
            # Contiguity check across the whole span, inputs and target alike.
            if month_index[end + horizon] - month_index[start] != SEQUENCE_LENGTH - 1 + horizon:
                continue

            target_row = group.iloc[end + horizon]
            recent = slice(max(start, end - 2), end + 1)  # trailing 3 observed months
            full = slice(start, end + 1)

            sequences.append(weather[full])
            statics.append(
                [
                    target_row["structural_exposure"],
                    np.sin(2 * np.pi * target_row["month"] / 12),
                    np.cos(2 * np.pi * target_row["month"] / 12),
                    rain[recent].sum(),
                    rain[full].sum(),
                    np.maximum(temp[recent] - GROWING_BASE_TEMP_C, 0).sum(),
                    soil[recent].mean(),
                    soil[full].mean(),
                ]
            )
            targets.append(float(values[end + horizon]))
            persistence.append(float(values[end]))
            meta_rows.append(
                {
                    "region_id": region_id,
                    "year": int(target_row["year"]),
                    "month": int(target_row["month"]),
                    "date": target_row["date"],
                    "risk_score": float(target_row["risk_score"]),
                    "risk_level": int(target_row["risk_level"]),
                }
            )

    return ForecastDataset(
        sequences=np.asarray(sequences, dtype=np.float32),
        statics=np.asarray(statics, dtype=np.float32),
        targets=np.asarray(targets, dtype=np.float64),
        persistence=np.asarray(persistence, dtype=np.float64),
        meta=pd.DataFrame(meta_rows).reset_index(drop=True),
        panel=panel,
    )


def score_observation(
    region_id: str,
    month: int,
    rainfall_mm: float,
    temperature_c: float,
    soil_moisture_pct: float,
    vegetation_index: float,
    panel: pd.DataFrame | None = None,
) -> dict:
    """Scores a single fresh reading with the same index the history uses.

    This is what closes the loop between weekly ingestion and the dashboard.
    Ingestion writes a new ClimateSnapshot every week; without this, that row
    had no risk score attached, so the app showed last month's score beside
    this week's measurements.

    Deliberately routed through add_hazards on a one-row frame rather than
    reimplementing the arithmetic: a second copy of the hazard formula is a
    guarantee that the live score and the historical score eventually diverge.

    Raises LookupError if the region has no stored climatology for that
    calendar month -- an anomaly is undefined without a baseline, and a
    silently-invented one would be worse than no score.
    """
    panel = build_panel() if panel is None else panel
    cell = panel[(panel.region_id == region_id) & (panel.month == month)]
    if cell.empty:
        raise LookupError(f"No climatology for region '{region_id}' in calendar month {month}")

    reference = cell.iloc[0].copy()
    observed = {
        "rainfall_mm": rainfall_mm,
        "temperature_c": temperature_c,
        "soil_moisture_pct": soil_moisture_pct,
        "vegetation_index": vegetation_index,
    }
    for column, value in observed.items():
        reference[column] = value

    for column, key in [
        ("rainfall_mm", "rain"),
        ("soil_moisture_pct", "soil"),
        ("temperature_c", "temp"),
        ("vegetation_index", "ndvi"),
    ]:
        sigma = max(float(cell[column].std(ddof=0)), MIN_SIGMA[key])
        reference[f"z_{key}"] = (observed[column] - reference[f"climatology_{key}"]) / sigma

    # Transposing a Series to a one-row frame yields object dtype, which makes
    # scipy's norm.cdf raise on the anomaly columns. Rebuild it as a real
    # typed frame instead of casting after the fact.
    single_row = pd.DataFrame([reference.to_dict()])
    numeric_columns = single_row.columns.drop(["region_id", "date"], errors="ignore")
    single_row[numeric_columns] = single_row[numeric_columns].apply(pd.to_numeric, errors="coerce")

    scored = add_hazards(single_row).iloc[0]
    hazards = {
        "drought": float(scored["drought_index"]),
        "flood": float(scored["flood_exposure"]),
        "heat": float(scored["heat_stress"]),
    }
    return {
        "riskScore": round(float(scored["risk_score"]), 1),
        "riskLevel": int(scored["risk_level"]),
        "drought": hazards["drought"],
        "flood": hazards["flood"],
        "heat": hazards["heat"],
        "soil": float(scored["soil_deficit"]),
        "vegetation": float(scored["vegetation_stress"]),
        "dominantHazard": max(hazards, key=hazards.get),
    }


def latest_forecast_windows(panel: pd.DataFrame | None = None) -> tuple[np.ndarray, pd.DataFrame]:
    """Feature rows for the NEXT, not-yet-observed month of each region.

    build_forecast_dataset only emits windows whose target month exists in the
    record, because it needs a label. Serving is the opposite case: the target
    month is precisely the one we don't have yet. Same feature construction,
    deliberately sharing the arithmetic below rather than restating it, since a
    training/serving mismatch in feature order or scaling is the classic way a
    model that validated well produces nonsense in production.

    structural_exposure for the target month is available even though the month
    hasn't happened -- it's a property of the region and the calendar month, not
    of the weather.
    """
    panel = build_panel() if panel is None else panel
    panel = panel.copy()
    panel["month_index"] = panel["year"] * 12 + panel["month"]

    exposure_by_cell = panel.groupby(["region_id", "month"])["structural_exposure"].first()

    rows, meta_rows = [], []
    for region_id, group in panel.groupby("region_id"):
        group = group.sort_values("month_index").reset_index(drop=True)
        if len(group) < SEQUENCE_LENGTH:
            continue

        window = group.iloc[-SEQUENCE_LENGTH:]
        month_index = window["month_index"].to_numpy()
        if month_index[-1] - month_index[0] != SEQUENCE_LENGTH - 1:
            continue  # a gap in the most recent months; no reliable forecast

        last = window.iloc[-1]
        target_month_index = int(last["month_index"]) + FORECAST_HORIZON_MONTHS
        target_year, target_month = divmod(target_month_index - 1, 12)
        target_month += 1

        try:
            structural = float(exposure_by_cell.loc[(region_id, target_month)])
        except KeyError:
            continue

        rain = window["rainfall_mm"].to_numpy()
        temp = window["temperature_c"].to_numpy()
        soil = window["swvl2"].to_numpy()

        features = list(window[FORECAST_FEATURES].to_numpy(dtype=np.float32).ravel()) + [
            structural,
            np.sin(2 * np.pi * target_month / 12),
            np.cos(2 * np.pi * target_month / 12),
            rain[-3:].sum(),
            rain.sum(),
            np.maximum(temp[-3:] - GROWING_BASE_TEMP_C, 0).sum(),
            soil[-3:].mean(),
            soil.mean(),
        ]

        rows.append(features)
        meta_rows.append(
            {
                "region_id": region_id,
                "targetYear": target_year,
                "targetMonth": target_month,
                "lastObservedYear": int(last["year"]),
                "lastObservedMonth": int(last["month"]),
                "currentSoilAnomaly": float(last[FORECAST_TARGET]),
                "currentRiskScore": float(last["risk_score"]),
                "currentRiskLevel": int(last["risk_level"]),
            }
        )

    return np.asarray(rows, dtype=np.float32), pd.DataFrame(meta_rows)


def skill_scores(predicted: np.ndarray, observed: np.ndarray, persistence: np.ndarray) -> dict:
    """Scores a forecast against both baselines it has to beat.

    The target is already an anomaly, so "predict 0" IS the climatology
    forecast -- the seasonal normal, by construction. Reporting R^2 against
    that alone would be too easy for a variable with memory, hence the
    persistence comparison alongside it. A model that beats climatology but
    not persistence has learned only that soil moisture is autocorrelated,
    which is not worth deploying.
    """
    squared_error = float(((predicted - observed) ** 2).sum())
    climatology_error = float((observed**2).sum())  # anomaly target -> climatology is 0
    persistence_error = float(((persistence - observed) ** 2).sum())

    correlation = (
        float(np.corrcoef(predicted, observed)[0, 1])
        if observed.std() > 0 and predicted.std() > 0
        else 0.0
    )

    return {
        "mae": float(np.abs(predicted - observed).mean()),
        "rmse": float(np.sqrt(((predicted - observed) ** 2).mean())),
        "climatologyMae": float(np.abs(observed).mean()),
        "persistenceMae": float(np.abs(persistence - observed).mean()),
        "r2VsClimatology": 1 - squared_error / climatology_error if climatology_error > 0 else 0.0,
        "r2VsPersistence": 1 - squared_error / persistence_error if persistence_error > 0 else 0.0,
        "correlation": correlation,
    }


def temporal_split(meta: pd.DataFrame, val_start: str = "2024-08-01", test_start: str = "2025-08-01") -> dict:
    """Split by DATE, not at random.

    Random splitting is wrong here and was a real flaw in the previous run,
    which used a shuffled StratifiedKFold. Consecutive months in one region are
    strongly autocorrelated, and the 6-month input windows of adjacent samples
    physically overlap -- so a shuffled split puts near-duplicates of the
    validation rows into training and reports an accuracy that a deployed model
    will never reproduce. Splitting on time reproduces the real deployment
    question: fit on the past, predict a future you haven't seen.
    """
    dates = pd.to_datetime(meta["date"])
    return {
        "train": (dates < val_start).to_numpy(),
        "validation": ((dates >= val_start) & (dates < test_start)).to_numpy(),
        "test": (dates >= test_start).to_numpy(),
    }


def expanding_window_splits(meta: pd.DataFrame, n_folds: int = 5) -> list[tuple[np.ndarray, np.ndarray]]:
    """Time-series cross-validation: fold k trains on everything before a cut
    date and validates on the year that follows. The training window expands
    each fold; it never contains anything later than what it validates on.
    This is the honest analogue of k-fold for temporally ordered data."""
    dates = pd.to_datetime(meta["date"]).sort_values().unique()
    cuts = np.array_split(dates, n_folds + 1)

    splits = []
    for k in range(1, n_folds + 1):
        cut = cuts[k][0]
        next_cut = cuts[k][-1]
        train_mask = (pd.to_datetime(meta["date"]) < cut).to_numpy()
        val_mask = (
            (pd.to_datetime(meta["date"]) >= cut) & (pd.to_datetime(meta["date"]) <= next_cut)
        ).to_numpy()
        if train_mask.sum() == 0 or val_mask.sum() == 0:
            continue
        splits.append((train_mask, val_mask))
    return splits


if __name__ == "__main__":
    import sys

    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    panel = build_panel()
    panel.to_csv(ARTIFACTS_DIR / "training_panel.csv", index=False)

    print(f"Panel:    {len(panel)} region-months, {panel.region_id.nunique()} regions")
    print(f"          {panel.date.min():%Y-%m} to {panel.date.max():%Y-%m}")
    print(f"          climatology fitted on months before {CLIMATOLOGY_REFERENCE_END}\n")

    print("Deterministic risk index (powers the app's risk scores):")
    print(f"  risk_score {panel.risk_score.min():.1f} - {panel.risk_score.max():.1f}, mean {panel.risk_score.mean():.1f}")
    counts = panel.risk_level.value_counts().reindex(range(1, 6), fill_value=0)
    for level, count in counts.items():
        print(f"    level {level}: {count:5d}  ({count / len(panel) * 100:4.1f}%)")
    missing = [int(level) for level, count in counts.items() if count == 0]
    print(f"  classes with no examples: {missing or 'none'}")

    forecast = build_forecast_dataset(panel)
    print(f"\nForecast task ({FORECAST_TARGET}, +{FORECAST_HORIZON_MONTHS} month):")
    print(f"  {len(forecast.targets)} samples of {SEQUENCE_LENGTH} observed months")
    for name, mask in temporal_split(forecast.meta).items():
        span = forecast.meta.loc[mask, "date"]
        print(f"    {name:11s} {mask.sum():5d}  {span.min():%Y-%m} to {span.max():%Y-%m}")

    print(f"\nSaved panel to {ARTIFACTS_DIR / 'training_panel.csv'}")
