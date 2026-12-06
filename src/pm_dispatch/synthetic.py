"""Synthetic fleet telemetry with degradation curves that run to failure.

Every device has one latent failure mode (battery, motor or connectivity) and a Weibull
lifetime. In the ``lead`` days before failure the signals tied to that mode drift along an
accelerating curve. Healthy devices carry per-device baselines, sensor noise, dropouts and
short transient episodes that look like early degradation but resolve, so the model has
real false alarms to learn to ignore.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

SIGNALS: tuple[str, ...] = (
    "battery_v",
    "motor_current_a",
    "vibration_g",
    "rssi_dbm",
    "packet_loss_pct",
)
MODES: tuple[str, ...] = ("battery", "motor", "connectivity")
REGIONS: tuple[str, ...] = ("north", "south", "east", "west")
KINDS: tuple[str, ...] = ("hvac_compressor", "access_controller", "cooler_unit")
# Which signal columns each failure mode drives.
MODE_SIGNALS: dict[str, tuple[int, ...]] = {
    "battery": (0,),
    "motor": (1, 2),
    "connectivity": (3, 4),
}
KIND_CURRENT_SCALE = {"hvac_compressor": 8.0, "access_controller": 1.2, "cooler_unit": 4.5}


@dataclass(frozen=True)
class FleetConfig:
    n_devices: int = 1200
    horizon_days: int = 365
    weibull_shape: float = 2.8
    weibull_scale: float = 250.0
    lead_min: int = 30
    lead_max: int = 60
    curve_power: float = 1.8
    dropout_rate: float = 0.01
    transient_rate: float = 0.004
    seed: int = 7


@dataclass
class Fleet:
    """``devices`` holds ground truth (fail_day, mode); ``telemetry`` is what a platform sees."""

    devices: pd.DataFrame
    telemetry: pd.DataFrame
    config: FleetConfig


def generate_fleet(config: FleetConfig | None = None) -> Fleet:
    """Generate a fleet. Device ``d`` is down from day ``fail_day`` on and has no telemetry then."""
    cfg = config or FleetConfig()
    rng = np.random.default_rng(cfg.seed)
    n, horizon = cfg.n_devices, cfg.horizon_days

    mode_idx = rng.choice(len(MODES), size=n, p=[0.4, 0.35, 0.25])
    kind_idx = rng.integers(0, len(KINDS), size=n)
    region_idx = rng.integers(0, len(REGIONS), size=n)
    lifetime = cfg.weibull_scale * rng.weibull(cfg.weibull_shape, size=n)
    fail_day = np.maximum(np.ceil(lifetime), 25).astype(int)
    lead = rng.integers(cfg.lead_min, cfg.lead_max + 1, size=n)

    t = np.arange(horizon)
    sev = np.clip((t[None, :] - (fail_day - lead)[:, None]) / lead[:, None], 0.0, 1.0)
    sev = sev**cfg.curve_power

    # Per-device healthy baselines and full-degradation amplitudes, shape (n, 5).
    cur_scale = np.array([KIND_CURRENT_SCALE[KINDS[k]] for k in kind_idx])
    base = np.column_stack(
        [
            rng.normal(3.6, 0.04, n),
            cur_scale * rng.normal(1.0, 0.06, n),
            rng.normal(0.35, 0.04, n).clip(0.15),
            rng.normal(-62.0, 5.0, n),
            rng.normal(1.0, 0.25, n).clip(0.2),
        ]
    )
    # Some units degrade quietly: visibility scales how far signals move before failure.
    visibility = rng.uniform(0.35, 1.0, n)[:, None]
    amp = visibility * np.column_stack(
        [np.full(n, -0.55), 0.6 * base[:, 1], 2.5 * base[:, 2], np.full(n, -25.0), np.full(n, 30.0)]
    )
    noise_sd = np.column_stack(
        [np.full(n, 0.015), 0.04 * base[:, 1], 0.08 * base[:, 2], np.full(n, 2.5), np.full(n, 0.6)]
    )

    mode_mask = np.zeros((n, len(SIGNALS)))
    for i, m in enumerate(MODES):
        mode_mask[np.ix_(mode_idx == i, list(MODE_SIGNALS[m]))] = 1.0

    effect = sev[:, :, None] * mode_mask[:, None, :]  # (n, T, 5)

    # Transient episodes: short, partial, on any signal, unrelated to failure.
    starts = rng.random((n, horizon)) < cfg.transient_rate
    for d, day in zip(*np.nonzero(starts), strict=True):
        dur = int(rng.integers(3, 6))
        sig = int(rng.integers(0, len(SIGNALS)))
        effect[d, day : day + dur, sig] += rng.uniform(0.3, 0.6)

    values = base[:, None, :] + amp[:, None, :] * effect
    values += rng.normal(size=values.shape) * noise_sd[:, None, :]
    values[:, :, 4] = np.clip(values[:, :, 4], 0.0, None)

    last_day = np.minimum(fail_day - 1, horizon - 1)
    alive = t[None, :] <= last_day[:, None]
    dropout = (rng.random((n, horizon)) < cfg.dropout_rate) & (t[None, :] >= 14)
    device_ids = np.array([f"D{i + 1:04d}" for i in range(n)])

    rows = np.nonzero(alive)
    telemetry = pd.DataFrame({"device_id": device_ids[rows[0]], "day": rows[1].astype(np.int32)})
    for s, name in enumerate(SIGNALS):
        col = values[:, :, s][rows].astype(np.float32)
        col[dropout[rows]] = np.nan
        telemetry[name] = col

    devices = pd.DataFrame(
        {
            "device_id": device_ids,
            "region": [REGIONS[i] for i in region_idx],
            "kind": [KINDS[i] for i in kind_idx],
            "mode": [MODES[i] for i in mode_idx],
            "fail_day": fail_day,
            "lead_days": lead,
        }
    )
    return Fleet(devices=devices, telemetry=telemetry, config=cfg)
