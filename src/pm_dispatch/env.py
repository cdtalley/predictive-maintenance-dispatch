"""Dispatch environment: the state the four agent tools read and write."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np
import pandas as pd

from pm_dispatch.diagnosis import condition, diagnose, mode_name
from pm_dispatch.dispatch import Scheduler
from pm_dispatch.features import LONG_WINDOW
from pm_dispatch.policy import FAULT_SKILL, PRIORITIES, SKILLS, Policy
from pm_dispatch.rul import RulModel
from pm_dispatch.synthetic import SIGNALS

Z_COLUMNS = [f"{s}__z7" for s in SIGNALS]


class RulPredictor(Protocol):
    def estimate(self, device_id: str, day: int) -> tuple[float, float]:
        """Return (rul_days, risk of failing within the policy horizon)."""


class ModelPredictor:
    """Scores every feature row once with a fitted RulModel; lookups are then dict hits."""

    def __init__(self, model: RulModel, features: pd.DataFrame, horizon_days: int) -> None:
        pred = model.predict(features)
        risk = model.risk_within(pred, horizon_days)
        keys = zip(features["device_id"], features["day"], strict=True)
        self._table = dict(zip(keys, zip(pred.tolist(), risk.tolist(), strict=True), strict=True))

    def estimate(self, device_id: str, day: int) -> tuple[float, float]:
        return self._table[(device_id, int(day))]


class FixedPredictor:
    """Predictions pinned per device. Used by golden scenarios to isolate tool-calling."""

    def __init__(self, table: dict[str, tuple[float, float]]) -> None:
        self._table = table

    def estimate(self, device_id: str, day: int) -> tuple[float, float]:
        return self._table[device_id]


@dataclass
class DispatchEnv:
    devices: pd.DataFrame
    telemetry: pd.DataFrame
    features: pd.DataFrame
    predictor: RulPredictor
    scheduler: Scheduler
    policy: Policy
    as_of: int

    def __post_init__(self) -> None:
        self._dev = self.devices.set_index("device_id")
        self._feat = self.features.set_index(["device_id", "day"]).sort_index()
        self._last_day = self.telemetry.groupby("device_id")["day"].max().to_dict()
        self._tele = self.telemetry.set_index(["device_id", "day"]).sort_index()

    # ---- tool implementations -------------------------------------------------

    def get_device_health(self, device_id: str) -> dict:
        if device_id not in self._dev.index:
            return {"status": "error", "error": "unknown_device", "device_id": device_id}
        region = str(self._dev.at[device_id, "region"])
        kind = str(self._dev.at[device_id, "kind"])
        base = {"device_id": device_id, "region": region, "kind": kind, "as_of_day": self.as_of}
        last = self._last_day.get(device_id, -1)
        if last < self.as_of:
            return {**base, "status": "failed", "last_seen_day": int(last)}
        if self.as_of < LONG_WINDOW - 1:
            return {**base, "status": "insufficient_data", "days_of_history": self.as_of + 1}
        z = self._feat.loc[(device_id, self.as_of), Z_COLUMNS].to_numpy(dtype=float)
        idx, score = diagnose(z)
        fault = mode_name(idx)
        latest = self._tele.loc[(device_id, self.as_of)]
        open_wo = self.scheduler.open_order_for(device_id)
        return {
            **base,
            "status": "ok",
            "condition": condition(float(score)),
            "suspected_fault": fault,
            "required_skill": FAULT_SKILL[fault],
            "drift_score": round(float(score), 2),
            "signal_z": {s: round(float(v), 2) for s, v in zip(SIGNALS, z, strict=True)},
            "latest": {
                s: None if pd.isna(latest[s]) else round(float(latest[s]), 3) for s in SIGNALS
            },
            "open_work_order": open_wo.work_order_id if open_wo else None,
        }

    def estimate_rul(self, device_id: str) -> dict:
        if device_id not in self._dev.index:
            return {"status": "error", "error": "unknown_device", "device_id": device_id}
        if (device_id, self.as_of) not in self._feat.index:
            return {"status": "error", "error": "no_features_for_day", "device_id": device_id}
        rul, risk = self.predictor.estimate(device_id, self.as_of)
        dispatch = self.policy.should_dispatch(risk)
        return {
            "status": "ok",
            "device_id": device_id,
            "rul_days_estimate": round(float(rul), 1),
            "risk_within_horizon": round(float(risk), 3),
            "horizon_days": self.policy.horizon_days,
            "risk_threshold": self.policy.risk_threshold,
            "dispatch_recommended": bool(dispatch),
            "priority": self.policy.priority(rul) if dispatch else None,
        }

    def create_work_order(
        self, device_id: str, priority: str, skill: str, reason: str, est_rul_days: float
    ) -> dict:
        if device_id not in self._dev.index:
            return {"status": "error", "error": "unknown_device", "device_id": device_id}
        if priority not in PRIORITIES:
            return {"status": "error", "error": "invalid_priority", "allowed": list(PRIORITIES)}
        if skill not in SKILLS:
            return {"status": "error", "error": "invalid_skill", "allowed": list(SKILLS)}
        existing = self.scheduler.open_order_for(device_id)
        if existing is not None:
            return {"status": "duplicate", "work_order_id": existing.work_order_id}
        wo = self.scheduler.create(device_id, priority, skill, est_rul_days, reason, self.as_of)
        return {"status": "created", **wo.to_dict()}

    def assign_technician(self, work_order_id: str) -> dict:
        wo = self.scheduler.orders.get(work_order_id)
        if wo is None:
            return {"status": "error", "error": "unknown_work_order"}
        region = str(self._dev.at[wo.device_id, "region"])
        return self.scheduler.assign(work_order_id, region, self.as_of)


def risk_ranked_devices(env: DispatchEnv, limit: int) -> list[str]:
    """Live devices on ``env.as_of`` ordered by model risk, highest first."""
    day_rows = env.features[env.features["day"] == env.as_of]
    risks = [env.predictor.estimate(d, env.as_of)[1] for d in day_rows["device_id"]]
    order = np.argsort(-np.asarray(risks), kind="stable")[:limit]
    return day_rows["device_id"].to_numpy()[order].tolist()
