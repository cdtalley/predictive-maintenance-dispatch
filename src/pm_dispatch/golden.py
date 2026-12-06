"""Golden scenarios that score the agent's tool-call correctness.

Predictions are pinned with :class:`FixedPredictor` so a scenario tests tool selection,
argument correctness and routing, not the RUL model. Each scenario states the exact tool-call
sequence expected, with the arguments and result fields that must hold.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from pm_dispatch.agent import ToolRecord, run_adk, run_direct
from pm_dispatch.dispatch import Scheduler
from pm_dispatch.env import DispatchEnv, FixedPredictor
from pm_dispatch.features import build_features
from pm_dispatch.policy import Policy
from pm_dispatch.synthetic import Fleet, FleetConfig, generate_fleet

Check = Any | Callable[[Any], bool]


@dataclass(frozen=True)
class Expected:
    tool: str
    args: dict[str, Check] = field(default_factory=dict)
    result: dict[str, Check] = field(default_factory=dict)


@dataclass
class Scenario:
    name: str
    description: str
    env: DispatchEnv
    device_ids: list[str]
    expected: list[Expected]


@dataclass
class ScenarioOutcome:
    name: str
    passed: bool
    calls_expected: int
    calls_actual: int
    calls_matched: int
    detail: str


def _holds(check: Check, value: Any) -> bool:
    return bool(check(value)) if callable(check) else value == check


def _call_matches(exp: Expected, rec: ToolRecord) -> bool:
    return (
        exp.tool == rec.name
        and all(k in rec.args and _holds(c, rec.args[k]) for k, c in exp.args.items())
        and all(k in rec.result and _holds(c, rec.result[k]) for k, c in exp.result.items())
    )


def score(scenario: Scenario, records: Sequence[ToolRecord]) -> ScenarioOutcome:
    """Position-by-position comparison. Extra or missing calls count against the scenario."""
    matched = sum(_call_matches(e, r) for e, r in zip(scenario.expected, records, strict=False))
    passed = matched == len(scenario.expected) == len(records)
    detail = "ok" if passed else "got: " + " > ".join(r.name for r in records)
    return ScenarioOutcome(
        scenario.name, passed, len(scenario.expected), len(records), matched, detail
    )


def _pick(devices: pd.DataFrame, mode: str, region: str | None = None) -> pd.Series:
    sel = devices[(devices["mode"] == mode) & devices["fail_day"].between(120, 340)]
    if region:
        sel = sel[sel["region"] == region]
    if sel.empty:
        raise LookupError(f"no {mode} device in region {region}")
    return sel.iloc[0]


def build_scenarios(fleet: Fleet | None = None) -> list[Scenario]:
    fleet = fleet or generate_fleet(FleetConfig(n_devices=240, seed=3))
    dev = fleet.devices
    feats = build_features(fleet.telemetry, fleet.config.horizon_days)

    def env_for(table: dict[str, tuple[float, float]], as_of: int) -> DispatchEnv:
        return DispatchEnv(
            dev, fleet.telemetry, feats, FixedPredictor(table), Scheduler(), Policy(), as_of
        )

    out: list[Scenario] = []

    # 1. Healthy device: check health and RUL, create nothing.
    healthy = dev[dev["fail_day"] >= fleet.config.horizon_days].iloc[0]
    out.append(
        Scenario(
            "healthy_no_action",
            "Healthy device, low risk: inspect, do not open an order.",
            env_for({healthy.device_id: (44.0, 0.02)}, 100),
            [healthy.device_id],
            [
                Expected("get_device_health", result={"status": "ok"}),
                Expected("estimate_rul", result={"dispatch_recommended": False}),
            ],
        )
    )

    # 2. Imminent battery failure: P1, electrical skill, same-region technician.
    b = _pick(dev, "battery", "north")
    env = env_for({b.device_id: (5.0, 0.97)}, int(b.fail_day) - 6)
    out.append(
        Scenario(
            "battery_imminent_p1",
            "Battery about to fail: P1 electrical order routed to a local technician.",
            env,
            [b.device_id],
            [
                Expected("get_device_health", result={"suspected_fault": "battery"}),
                Expected("estimate_rul", result={"priority": "P1"}),
                Expected(
                    "create_work_order",
                    args={"priority": "P1", "skill": "electrical"},
                    result={"status": "created"},
                ),
                Expected(
                    "assign_technician",
                    result={
                        "status": "assigned",
                        "technician_region": "north",
                        "out_of_region": False,
                    },
                ),
            ],
        )
    )

    # 3. Motor wear with moderate RUL: P2 mechanical.
    m = _pick(dev, "motor", "east")
    out.append(
        Scenario(
            "motor_wear_p2",
            "Motor wear, 12 days of life: P2 mechanical order.",
            env_for({m.device_id: (12.0, 0.8)}, int(m.fail_day) - 12),
            [m.device_id],
            [
                Expected("get_device_health", result={"suspected_fault": "motor"}),
                Expected("estimate_rul", result={"priority": "P2"}),
                Expected("create_work_order", args={"priority": "P2", "skill": "mechanical"}),
                Expected("assign_technician", result={"technician_region": "east"}),
            ],
        )
    )

    # 4. Connectivity in the west, where nobody has network skills: route out of region.
    c = _pick(dev, "connectivity", "west")
    out.append(
        Scenario(
            "connectivity_west_routes_out_of_region",
            "No local network technician: assign the best qualified one from another region.",
            env_for({c.device_id: (10.0, 0.75)}, int(c.fail_day) - 10),
            [c.device_id],
            [
                Expected("get_device_health", result={"suspected_fault": "connectivity"}),
                Expected("estimate_rul", result={"dispatch_recommended": True}),
                Expected("create_work_order", args={"skill": "network"}),
                Expected(
                    "assign_technician",
                    result={
                        "out_of_region": True,
                        "technician_region": lambda r: r != "west",
                        "scheduled_day": int(c.fail_day) - 10 + 2,
                    },
                ),
            ],
        )
    )

    # 5. Early drift, risk under the threshold: no order.
    e5 = _pick(dev, "battery", "south")
    out.append(
        Scenario(
            "below_threshold_no_order",
            "Early drift, risk 0.25 under the 0.5 threshold: watch, do not dispatch.",
            env_for({e5.device_id: (30.0, 0.25)}, int(e5.fail_day) - 35),
            [e5.device_id],
            [
                Expected("get_device_health", result={"status": "ok"}),
                Expected("estimate_rul", result={"dispatch_recommended": False}),
            ],
        )
    )

    # 6. Device already has an open order: do not create a duplicate.
    d6 = _pick(dev, "motor", "north")
    env6 = env_for({d6.device_id: (6.0, 0.9)}, int(d6.fail_day) - 6)
    existing = env6.scheduler.create(d6.device_id, "P1", "mechanical", 6.0, "earlier alert", 0)
    out.append(
        Scenario(
            "open_order_no_duplicate",
            "An order is already open: stop after the health check.",
            env6,
            [d6.device_id],
            [Expected("get_device_health", result={"open_work_order": existing.work_order_id})],
        )
    )

    # 7. Unknown device id: one error result, nothing else.
    out.append(
        Scenario(
            "unknown_device_handled",
            "Unknown id: the tool returns an error and the agent moves on.",
            env_for({}, 100),
            ["D9999"],
            [Expected("get_device_health", result={"status": "error", "error": "unknown_device"})],
        )
    )

    # 8. Not enough history: no RUL call, no order.
    young = dev.iloc[0]
    out.append(
        Scenario(
            "insufficient_history_skipped",
            "Five days of telemetry: too little to window, skip it.",
            env_for({young.device_id: (10.0, 0.9)}, 5),
            [young.device_id],
            [Expected("get_device_health", result={"status": "insufficient_data"})],
        )
    )

    # 9. Mixed batch: one dispatch, one watch, one unknown id.
    m9 = _pick(dev, "motor", "south")
    c9 = dev[dev["fail_day"] >= fleet.config.horizon_days].iloc[1]
    as_of = int(m9.fail_day) - 9
    table = {m9.device_id: (9.0, 0.85), c9.device_id: (40.0, 0.05)}
    out.append(
        Scenario(
            "mixed_batch",
            "Three ids: order for the risky motor, none for the quiet device, error for the typo.",
            env_for(table, as_of),
            [m9.device_id, c9.device_id, "D9998"],
            [
                Expected("get_device_health", args={"device_id": m9.device_id}),
                Expected("estimate_rul", args={"device_id": m9.device_id}),
                Expected("create_work_order", args={"device_id": m9.device_id, "priority": "P2"}),
                Expected("assign_technician", result={"status": "assigned"}),
                Expected("get_device_health", args={"device_id": c9.device_id}),
                Expected("estimate_rul", result={"dispatch_recommended": False}),
                Expected("get_device_health", result={"error": "unknown_device"}),
            ],
        )
    )
    return out


def run_golden(use_adk: bool = False, fleet: Fleet | None = None) -> dict[str, Any]:
    """Run every scenario and report trace-level and call-level correctness."""
    outcomes = []
    for sc in build_scenarios(fleet):
        records = (
            run_adk(sc.env, sc.device_ids, offline=True).records
            if use_adk
            else run_direct(sc.env, sc.device_ids)
        )
        outcomes.append(score(sc, records))
    expected_calls = sum(o.calls_expected for o in outcomes)
    return {
        "runner": "adk_offline" if use_adk else "direct",
        "scenarios": len(outcomes),
        "scenarios_passed": sum(o.passed for o in outcomes),
        "tool_calls_expected": expected_calls,
        "tool_calls_correct": sum(o.calls_matched for o in outcomes),
        "details": [o.__dict__ for o in outcomes],
    }
