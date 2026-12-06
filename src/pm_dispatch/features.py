"""Windowed features computed from trailing telemetry only, plus label construction.

A feature row for (device, day t) uses days <= t. Labels are the remaining useful life in
days, capped, because beyond the cap nobody acts on the difference.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from pm_dispatch.synthetic import SIGNALS

SHORT_WINDOW = 7
LONG_WINDOW = 14
BASELINE_DAYS = 14
STATS = ("m7", "std7", "slope14", "z7", "dev14")
# Device age is deliberately not a feature: under right-censored labels the newest training
# rows all come from devices that already failed, so age would learn "old means about to fail"
# and then extrapolate badly on later days.
FEATURE_COLUMNS: list[str] = [f"{s}__{k}" for s in SIGNALS for k in STATS]


def _pad_front(a: np.ndarray, width: int) -> np.ndarray:
    pad = np.full((a.shape[0], width - 1, *a.shape[2:]), np.nan, dtype=a.dtype)
    return np.concatenate([pad, a], axis=1)


def build_features(telemetry: pd.DataFrame, horizon_days: int | None = None) -> pd.DataFrame:
    """One row per (device_id, day) with a full 14-day window and a live device."""
    ids = np.sort(telemetry["device_id"].unique())
    n_days = int(horizon_days or telemetry["day"].max() + 1)
    pos = pd.Series(np.arange(len(ids)), index=ids)
    d_idx = pos[telemetry["device_id"]].to_numpy()
    t_idx = telemetry["day"].to_numpy()

    last_day = np.full(len(ids), -1)
    np.maximum.at(last_day, d_idx, t_idx)

    raw = np.full((len(ids), n_days, len(SIGNALS)), np.nan, dtype=np.float32)
    raw[d_idx, t_idx] = telemetry[list(SIGNALS)].to_numpy(dtype=np.float32)
    # Fill sensor dropouts inside each device's life, never past its last day.
    for s in range(len(SIGNALS)):
        frame = pd.DataFrame(raw[:, :, s])
        raw[:, :, s] = frame.ffill(axis=1).bfill(axis=1).to_numpy(dtype=np.float32)
    days = np.arange(n_days)
    live = days[None, :] <= last_day[:, None]
    raw[~live] = np.nan

    base = raw[:, :BASELINE_DAYS, :]
    base_mean = base.mean(axis=1)
    base_std = np.maximum(base.std(axis=1), 1e-3)

    short = sliding_window_view(raw, SHORT_WINDOW, axis=1)  # (D, T-6, S, 7)
    m7 = _pad_front(short.mean(axis=-1), SHORT_WINDOW)
    std7 = _pad_front(short.std(axis=-1), SHORT_WINDOW)
    long = sliding_window_view(raw, LONG_WINDOW, axis=1)
    m14 = _pad_front(long.mean(axis=-1), LONG_WINDOW)
    k = np.arange(LONG_WINDOW, dtype=np.float32)
    k -= k.mean()
    slope14 = _pad_front((long * k).sum(axis=-1) / (k**2).sum(), LONG_WINDOW)

    z7 = (m7 - base_mean[:, None, :]) / base_std[:, None, :]
    dev14 = (m14 - base_mean[:, None, :]) / base_std[:, None, :]
    stats = {"m7": m7, "std7": std7, "slope14": slope14, "z7": z7, "dev14": dev14}

    valid = live & (days[None, :] >= LONG_WINDOW - 1)
    dev_rows, day_rows = np.nonzero(valid)
    out: dict[str, np.ndarray] = {
        "device_id": ids[dev_rows],
        "day": day_rows.astype(np.int32),
    }
    for s, name in enumerate(SIGNALS):
        for key in STATS:
            out[f"{name}__{key}"] = stats[key][dev_rows, day_rows, s].astype(np.float32)
    return pd.DataFrame(out)


def add_labels(features: pd.DataFrame, devices: pd.DataFrame, cap_days: int) -> pd.DataFrame:
    """Attach ground-truth ``true_rul`` and ``rul`` (capped). Simulation truth, not observable."""
    fail = devices.set_index("device_id")["fail_day"]
    out = features.copy()
    out["true_rul"] = (fail.reindex(out["device_id"]).to_numpy() - out["day"].to_numpy()).astype(
        np.float32
    )
    out["rul"] = np.minimum(out["true_rul"], cap_days).astype(np.float32)
    return out


def matured_mask(
    frame: pd.DataFrame, devices: pd.DataFrame, as_of: int, cap_days: int
) -> pd.Series:
    """Rows whose capped label was knowable on day ``as_of``.

    A row from day t is labeled if the device had already failed (RUL known exactly) or if
    at least ``cap_days`` of life remained after t, so the label is the cap. Rows in between
    would need the future to label, so they are excluded rather than guessed.
    """
    fail = devices.set_index("device_id")["fail_day"].reindex(frame["device_id"]).to_numpy()
    day = frame["day"].to_numpy()
    known = (day <= as_of) & ((fail <= as_of) | (day <= as_of - cap_days))
    return pd.Series(known, index=frame.index)
