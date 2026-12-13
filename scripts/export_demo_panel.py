"""Export docs/demo_panel.json for the browser demo.

Requires the package installed (sklearn, pandas). Not used by the Vercel build;
the committed JSON is what scripts/build_site.py embeds.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from pm_dispatch.diagnosis import condition, diagnose, mode_name
from pm_dispatch.dispatch import default_technicians
from pm_dispatch.env import ModelPredictor
from pm_dispatch.features import add_labels, build_features, matured_mask
from pm_dispatch.policy import FAULT_SKILL, Policy
from pm_dispatch.rul import DEFAULT_CAP_DAYS, RulModel
from pm_dispatch.synthetic import MODES, REGIONS, SIGNALS, FleetConfig, generate_fleet

ROOT = Path(__file__).resolve().parent.parent
AS_OF = 160
N_DEVICES = 240
SEED = 7


def _take(df: pd.DataFrame, n: int, used: set[str]) -> list[str]:
    got: list[str] = []
    for mode in MODES:
        for region in REGIONS:
            if len(got) >= n:
                break
            sub = df[(df.mode == mode) & (df.region == region) & (~df.device_id.isin(used | set(got)))]
            if len(sub):
                got.append(str(sub.iloc[0].device_id))
    for _, row in df.iterrows():
        if len(got) >= n:
            break
        did = str(row.device_id)
        if did not in used and did not in got:
            got.append(did)
    return got


def main() -> None:
    cfg = FleetConfig(n_devices=N_DEVICES, seed=SEED)
    fleet = generate_fleet(cfg)
    feats = add_labels(build_features(fleet.telemetry, cfg.horizon_days), fleet.devices, DEFAULT_CAP_DAYS)
    train_end, test_start = 100, 140
    train = feats[matured_mask(feats, fleet.devices, train_end, DEFAULT_CAP_DAYS)]
    calib = feats[(feats.day > train_end) & matured_mask(feats, fleet.devices, test_start, DEFAULT_CAP_DAYS)]
    model = RulModel(seed=0, max_iter=200).fit(train, train["rul"].to_numpy())
    model.calibrate(calib, calib["rul"].to_numpy())

    alive = fleet.devices[fleet.devices.fail_day > AS_OF].copy()
    soon = alive[(alive.fail_day >= AS_OF + 5) & (alive.fail_day <= AS_OF + 45)].sort_values("fail_day")
    mid = alive[(alive.fail_day > AS_OF + 45) & (alive.fail_day <= AS_OF + 90)].sort_values("fail_day")
    late = alive[alive.fail_day > AS_OF + 90].sort_values("fail_day")
    used: set[str] = set()
    ids: list[str] = []
    for pool, n in ((soon, 8), (mid, 5), (late, 5)):
        batch = _take(pool, n, used)
        ids.extend(batch)
        used.update(batch)

    z_cols = [f"{s}__z7" for s in SIGNALS]
    feat_idx = feats.set_index(["device_id", "day"])
    pred = ModelPredictor(model, feats, Policy().horizon_days)
    devices_out = []
    for did in ids:
        if (did, AS_OF) not in feat_idx.index:
            continue
        drow = fleet.devices.set_index("device_id").loc[did]
        tele = fleet.telemetry[
            (fleet.telemetry.device_id == did) & (fleet.telemetry.day.between(AS_OF - 44, AS_OF))
        ].sort_values("day")
        z = feat_idx.loc[(did, AS_OF), z_cols].to_numpy(dtype=float)
        idx, score = diagnose(z)
        fault = mode_name(idx)
        rul, risk = pred.estimate(did, AS_OF)
        devices_out.append(
            {
                "device_id": did,
                "region": str(drow.region),
                "kind": str(drow.kind),
                "true_mode": str(drow.mode),
                "fail_day": int(drow.fail_day),
                "true_rul_days": int(drow.fail_day) - AS_OF,
                "as_of_day": AS_OF,
                "condition": condition(float(score)),
                "suspected_fault": fault,
                "required_skill": FAULT_SKILL[fault],
                "drift_score": round(float(score), 2),
                "signal_z": {s: round(float(v), 2) for s, v in zip(SIGNALS, z, strict=True)},
                "rul_days_estimate": round(float(rul), 1),
                "risk_within_horizon": round(float(risk), 3),
                "horizon_days": 21,
                "trace_days": tele.day.astype(int).tolist(),
                "traces": {
                    s: [None if pd.isna(v) else round(float(v), 3) for v in tele[s].tolist()]
                    for s in SIGNALS
                },
                "latest": {
                    s: None if pd.isna(tele.iloc[-1][s]) else round(float(tele.iloc[-1][s]), 3)
                    for s in SIGNALS
                },
            }
        )
    devices_out.sort(key=lambda d: -d["risk_within_horizon"])
    techs = [
        {
            "tech_id": t.tech_id,
            "region": t.region,
            "skills": sorted(t.skills),
            "daily_capacity": t.daily_capacity,
        }
        for t in default_technicians()
    ]
    out = {
        "data": "synthetic",
        "label": (
            "Interactive demo panel from a 240-device synthetic fleet (seed 7), scored at day 160 "
            "with a fitted RUL model. Not the full 1,200-device published run."
        ),
        "as_of_day": AS_OF,
        "fleet_size_generated": N_DEVICES,
        "seed": SEED,
        "signals": list(SIGNALS),
        "signal_labels": {
            "battery_v": "Battery (V)",
            "motor_current_a": "Motor current (A)",
            "vibration_g": "Vibration (g)",
            "rssi_dbm": "RSSI (dBm)",
            "packet_loss_pct": "Packet loss (%)",
        },
        "devices": devices_out,
        "technicians": techs,
        "panel_threshold_sensitivity": [
            {
                "threshold": th,
                "dispatch_count": sum(1 for d in devices_out if d["risk_within_horizon"] >= th),
            }
            for th in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
        ],
        "policy_defaults": {
            "risk_threshold": 0.8,
            "horizon_days": 21,
            "p1_rul_days": 7,
            "p2_rul_days": 14,
        },
        "cost_assumptions": {
            "unplanned_downtime_h": 48.0,
            "planned_downtime_h": 2.0,
            "downtime_cost_per_h": 120.0,
            "emergency_roll_cost": 400.0,
            "planned_roll_cost": 180.0,
        },
    }
    path = ROOT / "docs" / "demo_panel.json"
    path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {path} ({len(devices_out)} devices, {path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
