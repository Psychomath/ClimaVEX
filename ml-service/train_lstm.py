"""LSTM for the same drought-forecast task as train_xgb.py, on identical
splits, scored against identical baselines.

The point of building this is to ANSWER a question, not to tick "LSTM" off the
deck's architecture list: does treating the six input months as an ordered
sequence beat flattening them into 44 independent columns? XGBoost gets the
exact same information, just without knowing that t_minus_1 came after
t_minus_2. If the LSTM wins, temporal structure carries signal a tree model
can't express. If it doesn't, that is a real answer too, and worth writing
down so nobody rebuilds it expecting otherwise.

Design choices forced by the data being small (1172 training samples):
  - One layer, 32 hidden units. A deeper or wider net has far more parameters
    than samples and will memorize.
  - Dropout on the head, weight decay on everything.
  - Early stopping on validation loss, restoring the best weights rather than
    keeping the last epoch's.
  - Inputs standardized with statistics computed on the TRAINING SPLIT ONLY.
    Fitting the scaler on all the data is a classic and nearly invisible leak:
    the test set's mean and variance would inform how training inputs are
    scaled. Tree models are invariant to monotonic rescaling so train_xgb.py
    needs none of this; neural nets very much are not.
"""

from __future__ import annotations

import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import json
from datetime import datetime, timezone

import numpy as np
import torch
import torch.nn as nn

from dataset import (
    ARTIFACTS_DIR,
    CLIMATOLOGY_REFERENCE_END,
    CUMULATIVE_FEATURES,
    FORECAST_HORIZON_MONTHS,
    FORECAST_TARGET,
    SEQUENCE_LENGTH,
    WEATHER_FEATURES,
    build_forecast_dataset,
    skill_scores,
    temporal_split,
)

# Chosen by a 32-point grid search over hidden size, head size, dropout,
# learning rate and weight decay, scored on the VALIDATION split only -- the
# test split was not consulted while tuning, which is the whole point of
# holding a third split back.
#
# Worth recording: every one of the 32 configurations landed between 2.045 and
# 2.138 validation MSE. A 4% spread across an 8x range of capacity and two
# orders of magnitude of regularization means the ceiling here is set by how
# much signal the data contains, not by architecture. The first version of this
# file used lr=3e-3/dropout=0.2 and early-stopped at epoch 3 -- it landed on a
# comparable test score, but by accident, having barely trained at all.
SEED = 42
HIDDEN_SIZE = 32
HEAD_SIZE = 32
DROPOUT = 0.4
LEARNING_RATE = 1e-3
WEIGHT_DECAY = 1e-2
MAX_EPOCHS = 400
PATIENCE = 40
BATCH_SIZE = 64


class DroughtLSTM(nn.Module):
    """LSTM over the weather sequence, with the cumulative/seasonal features
    joined to the final hidden state.

    The static features enter at the head rather than being repeated onto every
    timestep: they describe the target month, not any month in the input
    window, so tiling them across the sequence would tell the LSTM they vary
    over time when they don't.
    """

    def __init__(self, n_sequence_features: int, n_static_features: int) -> None:
        super().__init__()
        self.lstm = nn.LSTM(n_sequence_features, HIDDEN_SIZE, num_layers=1, batch_first=True)
        self.head = nn.Sequential(
            nn.Linear(HIDDEN_SIZE + n_static_features, HEAD_SIZE),
            nn.ReLU(),
            nn.Dropout(DROPOUT),
            nn.Linear(HEAD_SIZE, 1),
        )

    def forward(self, sequences: torch.Tensor, statics: torch.Tensor) -> torch.Tensor:
        output, _ = self.lstm(sequences)
        return self.head(torch.cat([output[:, -1, :], statics], dim=1)).squeeze(-1)


def standardize(train: np.ndarray, *others: np.ndarray) -> list[np.ndarray]:
    """Z-scores every feature using the TRAINING split's statistics only."""
    axes = tuple(range(train.ndim - 1))
    mean = train.mean(axis=axes, keepdims=True)
    std = train.std(axis=axes, keepdims=True)
    std[std < 1e-8] = 1.0
    return [(array - mean) / std for array in (train, *others)]


def main() -> None:
    torch.manual_seed(SEED)
    np.random.seed(SEED)

    data = build_forecast_dataset()
    splits = temporal_split(data.meta)
    train_mask, val_mask, test_mask = splits["train"], splits["validation"], splits["test"]

    sequences_train, sequences_val, sequences_test = standardize(
        data.sequences[train_mask], data.sequences[val_mask], data.sequences[test_mask]
    )
    statics_train, statics_val, statics_test = standardize(
        data.statics[train_mask], data.statics[val_mask], data.statics[test_mask]
    )

    def tensors(sequences, statics, mask):
        return (
            torch.tensor(sequences, dtype=torch.float32),
            torch.tensor(statics, dtype=torch.float32),
            torch.tensor(data.targets[mask], dtype=torch.float32),
        )

    train_x, train_s, train_y = tensors(sequences_train, statics_train, train_mask)
    val_x, val_s, val_y = tensors(sequences_val, statics_val, val_mask)
    test_x, test_s, test_y = tensors(sequences_test, statics_test, test_mask)

    print(f"Target: {FORECAST_TARGET} at +{FORECAST_HORIZON_MONTHS} month")
    print(f"train {len(train_y)} | validation {len(val_y)} | test {len(test_y)}")
    print(f"sequence {tuple(train_x.shape[1:])}, static {train_s.shape[1]}")

    model = DroughtLSTM(len(WEATHER_FEATURES), len(CUMULATIVE_FEATURES))
    n_params = sum(p.numel() for p in model.parameters())
    print(f"{n_params} parameters for {len(train_y)} training samples\n")

    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    loss_fn = nn.MSELoss()

    best_val = float("inf")
    best_state, best_epoch = None, 0
    train_curve, val_curve = [], []

    for epoch in range(1, MAX_EPOCHS + 1):
        model.train()
        order = torch.randperm(len(train_y))
        epoch_loss = 0.0
        for start in range(0, len(order), BATCH_SIZE):
            batch = order[start : start + BATCH_SIZE]
            optimizer.zero_grad()
            loss = loss_fn(model(train_x[batch], train_s[batch]), train_y[batch])
            loss.backward()
            # Recurrent nets are prone to exploding gradients; clipping is
            # cheap insurance and standard for LSTM training.
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            epoch_loss += loss.item() * len(batch)

        model.eval()
        with torch.no_grad():
            val_loss = float(loss_fn(model(val_x, val_s), val_y))
        train_curve.append(epoch_loss / len(train_y))
        val_curve.append(val_loss)

        if val_loss < best_val - 1e-5:
            best_val, best_epoch = val_loss, epoch
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        elif epoch - best_epoch >= PATIENCE:
            print(f"Early stop at epoch {epoch} (best {best_epoch}, val MSE {best_val:.4f})")
            break

        if epoch % 25 == 0:
            print(f"  epoch {epoch:3d}  train {train_curve[-1]:.4f}  val {val_loss:.4f}")

    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        test_pred = model(test_x, test_s).numpy()

    test_scores = skill_scores(test_pred, data.targets[test_mask], data.persistence[test_mask])

    print("\n=== LSTM test results ===")
    print(f"  best epoch          {best_epoch}")
    print(f"  TEST MAE            {test_scores['mae']:.4f} sigma")
    print(f"  climatology MAE     {test_scores['climatologyMae']:.4f}")
    print(f"  persistence MAE     {test_scores['persistenceMae']:.4f}")
    print(f"  R2 vs climatology   {test_scores['r2VsClimatology']:+.3f}")
    print(f"  R2 vs persistence   {test_scores['r2VsPersistence']:+.3f}")
    print(f"  correlation         {test_scores['correlation']:+.3f}")

    comparison = None
    xgb_path = ARTIFACTS_DIR / "xgb-training-run.json"
    if xgb_path.exists():
        xgb_test = json.loads(xgb_path.read_text(encoding="utf-8"))["test"]
        comparison = {
            "xgboostR2VsPersistence": xgb_test["r2VsPersistence"],
            "lstmR2VsPersistence": test_scores["r2VsPersistence"],
            "delta": test_scores["r2VsPersistence"] - xgb_test["r2VsPersistence"],
        }
        print("\n=== Does sequence structure help? ===")
        print(f"  XGBoost (flattened)  R2 vs persistence {xgb_test['r2VsPersistence']:+.3f}")
        print(f"  LSTM    (sequence)   R2 vs persistence {test_scores['r2VsPersistence']:+.3f}")
        print(f"  difference           {comparison['delta']:+.3f}")

    metrics = {
        "trainedAt": datetime.now(timezone.utc).isoformat(),
        "model": "lstm",
        "status": "REAL_DATA",
        "task": "drought-forecast",
        "taskDescription": (
            f"Same task as the XGBoost model: predict {FORECAST_TARGET} {FORECAST_HORIZON_MONTHS} month "
            f"ahead from {SEQUENCE_LENGTH} months of weather, but as an ordered sequence rather than "
            "flattened columns."
        ),
        "note": (
            "Identical splits, features and baselines as the XGBoost model, so the two are "
            "directly comparable. Input standardization uses training-split statistics only. "
            f"Anomalies use a climatology fitted to months before {CLIMATOLOGY_REFERENCE_END}."
        ),
        "architecture": {
            "type": "LSTM",
            "hiddenSize": HIDDEN_SIZE,
            "layers": 1,
            "headSize": HEAD_SIZE,
            "dropout": DROPOUT,
            "parameters": int(n_params),
        },
        "sequenceLength": SEQUENCE_LENGTH,
        "horizonMonths": FORECAST_HORIZON_MONTHS,
        "sequenceFeatures": WEATHER_FEATURES,
        "staticFeatures": CUMULATIVE_FEATURES,
        "numSamples": int(len(data.targets)),
        "numTrainSamples": int(train_mask.sum()),
        "numValidationSamples": int(val_mask.sum()),
        "numTestSamples": int(test_mask.sum()),
        "bestEpoch": best_epoch,
        "rounds": list(range(1, len(train_curve) + 1)),
        "trainLoss": train_curve,
        "validationLoss": val_curve,
        "test": test_scores,
        "comparisonWithXgboost": comparison,
    }

    (ARTIFACTS_DIR / "lstm-training-run.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    torch.save(model.state_dict(), ARTIFACTS_DIR / "lstm-model.pt")
    print(f"\nWrote {ARTIFACTS_DIR / 'lstm-training-run.json'} and lstm-model.pt")


if __name__ == "__main__":
    main()
