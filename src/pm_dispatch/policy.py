"""Risk-to-work-order policy and the cost assumptions used to evaluate it."""

from __future__ import annotations

from dataclasses import dataclass

# Failure signature -> technician skill needed.
FAULT_SKILL: dict[str, str] = {
    "battery": "electrical",
    "motor": "mechanical",
    "connectivity": "network",
}
SKILLS: tuple[str, ...] = tuple(FAULT_SKILL.values())
PRIORITIES: tuple[str, ...] = ("P1", "P2", "P3")


@dataclass(frozen=True)
class Policy:
    """Open a work order when P(fail within ``horizon_days``) >= ``risk_threshold``."""

    risk_threshold: float = 0.5
    horizon_days: int = 21
    p1_rul_days: float = 7.0
    p2_rul_days: float = 14.0

    def should_dispatch(self, risk: float) -> bool:
        return risk >= self.risk_threshold

    def priority(self, rul_days: float) -> str:
        if rul_days <= self.p1_rul_days:
            return "P1"
        if rul_days <= self.p2_rul_days:
            return "P2"
        return "P3"


@dataclass(frozen=True)
class Costs:
    """Business assumptions. These are inputs to the simulation, not measurements."""

    unplanned_downtime_h: float = 48.0
    planned_downtime_h: float = 2.0
    downtime_cost_per_h: float = 120.0
    emergency_roll_cost: float = 400.0
    planned_roll_cost: float = 180.0
