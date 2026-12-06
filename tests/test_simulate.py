import json

import numpy as np

from pm_dispatch.cli import main
from pm_dispatch.simulate import _multiset_remaining


def test_baseline_matches_ground_truth(small_experiment):
    exp = small_experiment
    fail = exp.fleet.devices["fail_day"]
    truth = int(((fail > exp.test_start) & (fail < exp.fleet.config.horizon_days)).sum())
    assert exp.test.failures_baseline == truth


def test_accounting_is_consistent(small_experiment):
    t = small_experiment.test
    assert t.failures_policy == t.failures_baseline - t.failures_prevented
    assert t.truck_rolls_baseline == t.failures_baseline
    assert t.truck_rolls_policy == t.planned_visits + t.failures_policy
    assert t.cumulative_failures_baseline[-1] == t.failures_baseline
    assert t.cumulative_failures_policy[-1] == t.failures_policy
    assert all(
        p <= b
        for p, b in zip(t.cumulative_failures_policy, t.cumulative_failures_baseline, strict=True)
    )


def test_policy_beats_run_to_failure(small_experiment):
    t = small_experiment.test
    assert t.prevention_rate > 0.7
    assert t.downtime_h_avoided > 0
    assert t.cost_policy < t.cost_baseline


def test_threshold_is_chosen_on_data_before_the_test_window(small_experiment):
    grid = small_experiment.results["policy"]["tuning_grid_on_days_before_test"]
    chosen = small_experiment.results["policy"]["risk_threshold"]
    best = min(grid, key=lambda r: r["cost"])
    assert chosen == best["threshold"]


def test_multiset_remaining():
    out = _multiset_remaining(np.array([3, 3, 5, 8]), np.array([3, 8]))
    assert out.tolist() == [3, 5]


def test_cli_golden_and_simulate(tmp_path, capsys):
    assert main(["golden"]) == 0
    assert "9/9 scenarios" in capsys.readouterr().out
    assert main(["simulate", "--devices", "300", "--seed", "5", "--out", str(tmp_path)]) == 0
    data = json.loads((tmp_path / "results.json").read_text())
    assert data["data"] == "synthetic"
    assert data["agent_golden_scenarios"]["adk_offline"]["scenarios_passed"] == 9
    assert (tmp_path / "results.png").stat().st_size > 10_000
