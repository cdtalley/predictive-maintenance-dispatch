"""Failure-signature diagnosis from baseline-normalized signal drift (z-scores)."""

from __future__ import annotations

import numpy as np

from pm_dispatch.synthetic import MODES

WATCH_Z = 3.0
DEGRADED_Z = 8.0


def fault_scores(z: np.ndarray) -> np.ndarray:
    """Map z-scores over (battery_v, motor_current, vibration, rssi, packet_loss) to
    per-mode drift scores (battery, motor, connectivity). Works on any leading shape."""
    z = np.asarray(z, dtype=float)
    battery = -z[..., 0]
    motor = np.maximum(z[..., 1], z[..., 2])
    connectivity = np.maximum(-z[..., 3], z[..., 4])
    return np.stack([battery, motor, connectivity], axis=-1)


def diagnose(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (mode index, drift score of that mode) for each row of z-scores."""
    scores = fault_scores(z)
    return scores.argmax(axis=-1), scores.max(axis=-1)


def mode_name(index: int) -> str:
    return MODES[int(index)]


def condition(score: float) -> str:
    if score >= DEGRADED_Z:
        return "degraded"
    if score >= WATCH_Z:
        return "watch"
    return "normal"
