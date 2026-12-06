"""Remaining-useful-life model: gradient boosting on windowed features, time-based split.

The regressor predicts capped RUL. A separate empirical calibration step turns a point
estimate into ``P(true RUL <= horizon)``, which is what the dispatch policy actually needs.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from pm_dispatch.features import FEATURE_COLUMNS

DEFAULT_CAP_DAYS = 45
BIN_EDGES = np.array([0.0, 4.0, 8.0, 12.0, 16.0, 22.0, 30.0, 38.0, 1e9])
MIN_BIN_SAMPLES = 30


@dataclass
class RulModel:
    cap_days: int = DEFAULT_CAP_DAYS
    seed: int = 0
    max_iter: int = 200
    reg: HistGradientBoostingRegressor = field(init=False)
    _bin_truth: list[np.ndarray] = field(default_factory=list, init=False)
    _global_truth: np.ndarray = field(default_factory=lambda: np.empty(0), init=False)

    def __post_init__(self) -> None:
        self.reg = HistGradientBoostingRegressor(
            max_iter=self.max_iter,
            learning_rate=0.08,
            max_leaf_nodes=24,
            min_samples_leaf=40,
            l2_regularization=1.0,
            random_state=self.seed,
        )

    def fit(self, features: pd.DataFrame, rul: np.ndarray) -> RulModel:
        self.reg.fit(features[FEATURE_COLUMNS], rul)
        return self

    def predict(self, features: pd.DataFrame) -> np.ndarray:
        raw = self.reg.predict(features[FEATURE_COLUMNS])
        return np.clip(raw, 0.0, float(self.cap_days))

    def calibrate(self, features: pd.DataFrame, rul: np.ndarray) -> RulModel:
        """Store true capped RUL per predicted-RUL bin from data the model never trained on."""
        pred = self.predict(features)
        bins = np.digitize(pred, BIN_EDGES[1:-1])
        self._bin_truth = [np.sort(rul[bins == b]) for b in range(len(BIN_EDGES) - 1)]
        self._global_truth = np.sort(rul)
        return self

    def risk_within(self, pred: np.ndarray, horizon_days: float) -> np.ndarray:
        """P(true RUL <= horizon | predicted RUL bin), from the calibration slice."""
        if not self._bin_truth:
            raise RuntimeError("calibrate() must run before risk_within()")
        bins = np.digitize(pred, BIN_EDGES[1:-1])
        out = np.empty(len(pred))
        for b in np.unique(bins):
            truth = self._bin_truth[b]
            if len(truth) < MIN_BIN_SAMPLES:
                truth = self._global_truth
            out[bins == b] = np.searchsorted(truth, horizon_days, side="right") / len(truth)
        return out


def mae(true: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs(np.asarray(true) - np.asarray(pred))))


def rul_metrics(true: np.ndarray, pred: np.ndarray, baseline: float) -> dict[str, float]:
    """MAE overall and in the zone that matters (true RUL <= 14 days), vs a constant baseline."""
    true = np.asarray(true)
    near = true <= 14
    return {
        "mae_days": mae(true, pred),
        "mae_days_true_rul_le_14": mae(true[near], np.asarray(pred)[near]),
        "baseline_constant_mae_days": mae(true, np.full(len(true), baseline)),
        "baseline_constant_mae_days_true_rul_le_14": mae(true[near], np.full(near.sum(), baseline)),
        "n_rows": float(len(true)),
    }
