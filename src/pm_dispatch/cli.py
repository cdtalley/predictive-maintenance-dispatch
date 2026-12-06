"""Command line: ``simulate``, ``golden`` and ``agent``."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pm_dispatch.agent import live_model_available, run_adk
from pm_dispatch.dispatch import Scheduler
from pm_dispatch.env import DispatchEnv, ModelPredictor, risk_ranked_devices
from pm_dispatch.golden import run_golden
from pm_dispatch.plots import plot_results
from pm_dispatch.simulate import Experiment, run_experiment
from pm_dispatch.synthetic import FleetConfig


def _experiment(args: argparse.Namespace) -> Experiment:
    return run_experiment(FleetConfig(n_devices=args.devices, seed=args.seed))


def cmd_simulate(args: argparse.Namespace) -> int:
    exp = _experiment(args)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    golden_direct = run_golden(use_adk=False)
    golden_adk = run_golden(use_adk=True)
    results = {
        **exp.results,
        "agent_golden_scenarios": {
            "direct": {k: v for k, v in golden_direct.items() if k != "details"},
            "adk_offline": {k: v for k, v in golden_adk.items() if k != "details"},
            "details": golden_adk["details"],
        },
    }
    (out / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    test_rows = exp.features[
        (exp.features["day"] > exp.test_start)
        & (exp.features["day"] < exp.fleet.config.horizon_days)
    ]
    alive = exp.fleet.devices.set_index("device_id")["fail_day"]
    test_rows = test_rows[alive.reindex(test_rows["device_id"]).to_numpy() > exp.test_start]
    plot_results(exp.test, exp.model, test_rows, out / "results.png")
    s, r = exp.test, exp.results["rul_model_test"]
    print(
        f"RUL MAE {r['mae_days']:.2f} d (constant baseline {r['baseline_constant_mae_days']:.2f})"
    )
    print(
        f"failures {s.failures_baseline} -> {s.failures_policy} ({s.prevention_rate:.1%} prevented)"
    )
    print(
        f"unplanned downtime avoided {s.downtime_h_avoided:,.0f} h; truck rolls "
        f"{s.truck_rolls_baseline} -> {s.truck_rolls_policy}"
    )
    print(
        f"golden: {golden_adk['scenarios_passed']}/{golden_adk['scenarios']} scenarios "
        "(ADK offline)"
    )
    print(f"wrote {out / 'results.json'} and {out / 'results.png'}")
    return 0


def cmd_golden(args: argparse.Namespace) -> int:
    report = run_golden(use_adk=args.adk)
    for d in report["details"]:
        print(f"{'PASS' if d['passed'] else 'FAIL'}  {d['name']:<42} {d['detail']}")
    print(
        f"{report['scenarios_passed']}/{report['scenarios']} scenarios, "
        f"{report['tool_calls_correct']}/{report['tool_calls_expected']} tool calls correct "
        f"({report['runner']})"
    )
    return 0 if report["scenarios_passed"] == report["scenarios"] else 1


def cmd_agent(args: argparse.Namespace) -> int:
    exp = _experiment(args)
    cfg = exp.fleet.config
    if not 13 <= args.day < cfg.horizon_days:
        raise SystemExit(f"--day must be in [13, {cfg.horizon_days - 1}]")
    feats = exp.features
    env = DispatchEnv(
        exp.fleet.devices,
        exp.fleet.telemetry,
        feats,
        ModelPredictor(exp.model, feats[feats["day"] == args.day], exp.policy.horizon_days),
        Scheduler(),
        exp.policy,
        args.day,
    )
    ids = risk_ranked_devices(env, args.limit)
    mode = "live Gemini" if live_model_available() else "offline deterministic"
    print(f"Day {args.day}, mode: {mode}, reviewing {len(ids)} highest-risk devices")
    run = run_adk(env, ids)
    for rec in run.records:
        print(
            f"  {rec.name}({', '.join(f'{k}={v!r}' for k, v in rec.args.items() if k != 'reason')})"
        )
    print(run.final_text)
    for wo in env.scheduler.orders.values():
        print(
            f"  {wo.work_order_id} {wo.device_id} {wo.priority} {wo.skill:<10} "
            f"tech={wo.technician_id} visit_day={wo.scheduled_day}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pm-dispatch", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def fleet_args(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--devices", type=int, default=1200)
        sp.add_argument("--seed", type=int, default=7)

    s = sub.add_parser("simulate", help="train, tune, replay the test window, write results")
    fleet_args(s)
    s.add_argument("--out", default="docs")
    s.set_defaults(fn=cmd_simulate)

    g = sub.add_parser("golden", help="score the agent on golden scenarios")
    g.add_argument("--adk", action="store_true", help="run through the ADK runner (offline model)")
    g.set_defaults(fn=cmd_golden)

    a = sub.add_parser("agent", help="run the ADK agent on the riskiest devices for one day")
    fleet_args(a)
    a.add_argument("--day", type=int, default=260)
    a.add_argument("--limit", type=int, default=6)
    a.set_defaults(fn=cmd_agent)

    args = p.parse_args(argv)
    return int(args.fn(args))
