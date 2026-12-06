"""End-to-end experiment: train, calibrate, tune on past data, then replay the future.

Time layout (days): the model trains on labels knowable by ``train_end``; calibration and
threshold tuning use days (train_end, test_start]; every reported number comes from replaying
days >= test_start with the frozen model, policy and scheduler, and compares against a
run-to-failure baseline on the very same devices.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from pm_dispatch.diagnosis import diagnose
from pm_dispatch.dispatch import Scheduler
from pm_dispatch.features import add_labels, build_features, matured_mask
from pm_dispatch.policy import FAULT_SKILL, Costs, Policy
from pm_dispatch.rul import DEFAULT_CAP_DAYS, RulModel, rul_metrics
from pm_dispatch.synthetic import MODES, Fleet, FleetConfig, generate_fleet

THRESHOLD_GRID = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
Z_COLS = [
    f"{s}__z7"
    for s in ("battery_v", "motor_current_a", "vibration_g", "rssi_dbm", "packet_loss_pct")
]


@dataclass
class SimResult:
    window: tuple[int, int]
    devices_in_scope: int
    failures_baseline: int
    failures_policy: int
    failures_prevented: int
    prevention_rate: float
    orders_created: int
    planned_visits: int
    misrouted_visits: int
    early_replacements: int
    diagnosis_accuracy: float
    out_of_region_assignments: int
    unplanned_downtime_h_baseline: float
    unplanned_downtime_h_policy: float
    downtime_h_avoided: float
    truck_rolls_baseline: int
    truck_rolls_policy: int
    cost_baseline: float
    cost_policy: float
    mean_days_order_to_visit: float
    cumulative_failures_baseline: list[int]
    cumulative_failures_policy: list[int]

    def to_dict(self) -> dict:
        return asdict(self)


def score_frame(
    frame: pd.DataFrame, model: RulModel, devices: pd.DataFrame, horizon_days: int
) -> pd.DataFrame:
    """Attach predicted RUL, risk, diagnosed mode and device facts to feature rows."""
    out = frame[["device_id", "day"]].copy()
    out["pred"] = model.predict(frame)
    out["risk"] = model.risk_within(out["pred"].to_numpy(), horizon_days)
    idx, _ = diagnose(frame[Z_COLS].to_numpy(dtype=float))
    out["fault"] = idx
    info = devices.set_index("device_id")[["region", "mode", "fail_day"]]
    return out.join(info, on="device_id")


def simulate(
    scored: pd.DataFrame,
    policy: Policy,
    costs: Costs,
    start_day: int,
    end_day: int,
    cap_days: int = DEFAULT_CAP_DAYS,
) -> SimResult:
    """Replay as-of days [start_day, end_day). Failures counted: fail_day in (start, end)."""
    window = scored[(scored["day"] >= start_day) & (scored["day"] < end_day)]
    fleet_dev = window.drop_duplicates("device_id").set_index("device_id")
    fail_days = fleet_dev["fail_day"].to_numpy()
    in_window = (fail_days > start_day) & (fail_days < end_day)
    baseline_fail_days = np.sort(fail_days[in_window])
    fail_of = fleet_dev["fail_day"].to_dict()

    sched = Scheduler()
    ordered: set[str] = set()
    prevented_days: list[int] = []
    planned = misrouted = early = ooreg = 0
    diag_ok = 0
    waits: list[int] = []
    candidates = window[window["risk"] >= policy.risk_threshold]
    for day, rows in candidates.groupby("day", sort=True):
        rows = rows[~rows["device_id"].isin(ordered)].sort_values("risk", ascending=False)
        for r in rows.itertuples(index=False):
            skill = FAULT_SKILL[MODES[int(r.fault)]]
            wo = sched.create(
                r.device_id, policy.priority(r.pred), skill, r.pred, "model risk", int(day)
            )
            res = sched.assign(wo.work_order_id, r.region, int(day))
            ordered.add(r.device_id)
            if res.get("status") != "assigned":
                continue
            visit = int(res["scheduled_day"])
            ooreg += int(res["out_of_region"])
            true_skill = FAULT_SKILL[r.mode]
            diag_ok += int(skill == true_skill)
            fail_day = int(fail_of[r.device_id])
            if visit >= fail_day:
                continue  # device died first: the visit becomes the emergency repair
            planned += 1
            waits.append(visit - int(day))
            if skill != true_skill:
                misrouted += 1
                continue
            if fail_day - visit > cap_days:
                early += 1
            if start_day < fail_day < end_day:
                prevented_days.append(fail_day)

    n_base = len(baseline_fail_days)
    n_prev = len(prevented_days)
    n_policy = n_base - n_prev
    fixed = planned - misrouted
    horizon_days = np.arange(start_day, end_day)
    cum_base = np.searchsorted(baseline_fail_days, horizon_days, side="right")
    remaining = np.sort(np.setdiff1d(baseline_fail_days, np.array(prevented_days)))
    remaining = _multiset_remaining(baseline_fail_days, np.array(sorted(prevented_days)))
    cum_pol = np.searchsorted(remaining, horizon_days, side="right")

    down_base = n_base * costs.unplanned_downtime_h
    down_pol = n_policy * costs.unplanned_downtime_h + fixed * costs.planned_downtime_h
    unplanned_cost = (
        costs.unplanned_downtime_h * costs.downtime_cost_per_h + costs.emergency_roll_cost
    )
    planned_cost = costs.planned_downtime_h * costs.downtime_cost_per_h + costs.planned_roll_cost
    return SimResult(
        window=(start_day, end_day),
        devices_in_scope=len(fleet_dev),
        failures_baseline=n_base,
        failures_policy=n_policy,
        failures_prevented=n_prev,
        prevention_rate=n_prev / n_base if n_base else 0.0,
        orders_created=len(sched.orders),
        planned_visits=planned,
        misrouted_visits=misrouted,
        early_replacements=early,
        diagnosis_accuracy=diag_ok / max(len(sched.orders), 1),
        out_of_region_assignments=ooreg,
        unplanned_downtime_h_baseline=down_base,
        unplanned_downtime_h_policy=down_pol,
        downtime_h_avoided=down_base - down_pol,
        truck_rolls_baseline=n_base,
        truck_rolls_policy=planned + n_policy,
        cost_baseline=n_base * unplanned_cost,
        cost_policy=n_policy * unplanned_cost
        + fixed * planned_cost
        + misrouted * costs.planned_roll_cost,
        mean_days_order_to_visit=float(np.mean(waits)) if waits else 0.0,
        cumulative_failures_baseline=[int(x) for x in cum_base],
        cumulative_failures_policy=[int(x) for x in cum_pol],
    )


def _multiset_remaining(base: np.ndarray, removed: np.ndarray) -> np.ndarray:
    """``base`` minus ``removed`` as multisets of failure days (both sorted)."""
    counts = pd.Series(base).value_counts()
    for d in removed:
        counts[d] -= 1
    return np.repeat(counts.index.to_numpy(), counts.clip(lower=0).to_numpy()).astype(base.dtype)


def tune_threshold(
    scored: pd.DataFrame, costs: Costs, start_day: int, end_day: int, horizon_days: int
) -> tuple[float, list[dict]]:
    rows = []
    for thr in THRESHOLD_GRID:
        r = simulate(scored, Policy(thr, horizon_days), costs, start_day, end_day)
        rows.append(
            {
                "threshold": thr,
                "cost": r.cost_policy,
                "prevented": r.failures_prevented,
                "orders": r.orders_created,
            }
        )
    best = min(rows, key=lambda x: x["cost"])
    return best["threshold"], rows


@dataclass
class Experiment:
    fleet: Fleet
    features: pd.DataFrame
    model: RulModel
    policy: Policy
    costs: Costs
    test: SimResult
    results: dict
    train_end: int
    test_start: int


def run_experiment(
    config: FleetConfig | None = None,
    train_end: int = 150,
    test_start: int = 200,
    horizon_days: int = 21,
    costs: Costs | None = None,
    max_iter: int = 400,
) -> Experiment:
    cfg = config or FleetConfig()
    costs = costs or Costs()
    fleet = generate_fleet(cfg)
    feats = add_labels(
        build_features(fleet.telemetry, cfg.horizon_days), fleet.devices, DEFAULT_CAP_DAYS
    )

    train_mask = matured_mask(feats, fleet.devices, train_end, DEFAULT_CAP_DAYS)
    train = feats[train_mask]
    model = RulModel(seed=0, max_iter=max_iter).fit(train, train["rul"].to_numpy())

    calib_mask = (feats["day"] > train_end) & matured_mask(
        feats, fleet.devices, test_start, DEFAULT_CAP_DAYS
    )
    calib = feats[calib_mask]
    model.calibrate(calib, calib["rul"].to_numpy())

    scored = score_frame(feats[feats["day"] > train_end - 1], model, fleet.devices, horizon_days)
    threshold, grid = tune_threshold(scored, costs, train_end + 1, test_start, horizon_days)
    policy = Policy(threshold, horizon_days)
    test = simulate(scored, policy, costs, test_start, cfg.horizon_days)

    test_rows = feats[
        (feats["day"] > test_start)
        & (feats["day"] < cfg.horizon_days)
        & (
            fleet.devices.set_index("device_id")["fail_day"].reindex(feats["device_id"]).to_numpy()
            > test_start
        )
    ]
    test_pred = model.predict(test_rows)
    baseline_const = float(np.median(train["rul"]))
    rul = rul_metrics(test_rows["rul"].to_numpy(), test_pred, baseline_const)

    results = {
        "data": "synthetic",
        "fleet": {
            "devices": cfg.n_devices,
            "horizon_days": cfg.horizon_days,
            "failures_in_horizon": int((fleet.devices["fail_day"] < cfg.horizon_days).sum()),
            "seed": cfg.seed,
        },
        "split": {
            "train_labels_known_by_day": train_end,
            "calibration_and_tuning_days": [train_end + 1, test_start],
            "test_days": [test_start, cfg.horizon_days - 1],
            "train_rows": len(train),
            "calibration_rows": len(calib),
            "test_rows": len(test_rows),
        },
        "rul_model_test": rul,
        "policy": {
            "risk_threshold": policy.risk_threshold,
            "horizon_days": policy.horizon_days,
            "tuning_grid_on_days_before_test": grid,
        },
        "cost_assumptions": asdict(costs),
        "simulation_test": {
            k: v for k, v in test.to_dict().items() if not k.startswith("cumulative_")
        },
    }
    return Experiment(fleet, feats, model, policy, costs, test, results, train_end, test_start)
