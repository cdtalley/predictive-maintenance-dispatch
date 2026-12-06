"""Technicians, work orders and the routing heuristic (skill first, then region, then load)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any

from pm_dispatch.policy import PRIORITIES, SKILLS

OUT_OF_REGION_DELAY_DAYS = 1
OUT_OF_REGION_PENALTY = 1.5  # days-equivalent cost used only when ranking candidates


@dataclass(frozen=True)
class Technician:
    tech_id: str
    region: str
    skills: frozenset[str]
    daily_capacity: int = 2


@dataclass
class WorkOrder:
    work_order_id: str
    device_id: str
    priority: str
    skill: str
    est_rul_days: float
    reason: str
    created_day: int
    state: str = "open"  # open | assigned
    technician_id: str | None = None
    scheduled_day: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def default_technicians(daily_capacity: int = 2) -> list[Technician]:
    """Twelve technicians. The west region has nobody with network skills, on purpose."""
    layout = {
        "north": [{"electrical", "network"}, {"mechanical"}, {"electrical", "mechanical"}],
        "south": [{"electrical", "network"}, {"mechanical"}, {"electrical", "mechanical"}],
        "east": [{"electrical", "network"}, {"mechanical"}, {"electrical", "mechanical"}],
        "west": [{"electrical", "mechanical"}, {"mechanical"}, {"electrical"}],
    }
    techs = []
    for region, skill_sets in layout.items():
        for i, skills in enumerate(skill_sets, start=1):
            techs.append(
                Technician(f"{region[:1].upper()}{i}", region, frozenset(skills), daily_capacity)
            )
    return techs


class Scheduler:
    """Holds work orders and per-technician daily load; assigns the cheapest qualified tech."""

    def __init__(self, technicians: list[Technician] | None = None) -> None:
        self.technicians = technicians or default_technicians()
        self.orders: dict[str, WorkOrder] = {}
        self._load: dict[tuple[str, int], int] = defaultdict(int)
        self._seq = 0

    def open_order_for(self, device_id: str) -> WorkOrder | None:
        for wo in self.orders.values():
            if wo.device_id == device_id:
                return wo
        return None

    def create(
        self,
        device_id: str,
        priority: str,
        skill: str,
        est_rul_days: float,
        reason: str,
        day: int,
    ) -> WorkOrder:
        if priority not in PRIORITIES:
            raise ValueError(f"priority must be one of {PRIORITIES}")
        if skill not in SKILLS:
            raise ValueError(f"skill must be one of {SKILLS}")
        self._seq += 1
        wo = WorkOrder(
            f"WO-{self._seq:05d}", device_id, priority, skill, float(est_rul_days), reason, day
        )
        self.orders[wo.work_order_id] = wo
        return wo

    def _first_free_day(self, tech: Technician, start_day: int) -> int:
        day = start_day
        while self._load[(tech.tech_id, day)] >= tech.daily_capacity:
            day += 1
        return day

    def assign(self, work_order_id: str, device_region: str, as_of_day: int) -> dict[str, Any]:
        """Pick the qualified technician with the lowest (delay + travel penalty) cost."""
        wo = self.orders.get(work_order_id)
        if wo is None:
            return {"status": "error", "error": "unknown_work_order"}
        if wo.state == "assigned":
            return {"status": "already_assigned", **wo.to_dict()}
        qualified = [t for t in self.technicians if wo.skill in t.skills]
        if not qualified:
            return {"status": "error", "error": "no_technician_with_skill", "skill": wo.skill}
        best: tuple[float, str, Technician, int, int] | None = None
        for tech in qualified:
            free = self._first_free_day(tech, as_of_day + 1)
            local = tech.region == device_region
            visit = free + (0 if local else OUT_OF_REGION_DELAY_DAYS)
            cost = (free - (as_of_day + 1)) + (0.0 if local else OUT_OF_REGION_PENALTY)
            key = (cost, tech.tech_id, tech, free, visit)
            if best is None or key[:2] < best[:2]:
                best = key
        assert best is not None
        _, _, tech, free, visit = best
        self._load[(tech.tech_id, free)] += 1
        wo.state, wo.technician_id, wo.scheduled_day = "assigned", tech.tech_id, visit
        return {
            "status": "assigned",
            "work_order_id": wo.work_order_id,
            "technician_id": tech.tech_id,
            "technician_region": tech.region,
            "out_of_region": tech.region != device_region,
            "scheduled_day": visit,
        }
