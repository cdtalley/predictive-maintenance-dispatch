import pytest

from pm_dispatch.agent import (
    PlannerLlm,
    ToolRecord,
    build_adk_agent,
    build_tools,
    plan_next,
    run_adk,
    run_direct,
)
from pm_dispatch.dispatch import Scheduler
from pm_dispatch.env import DispatchEnv, FixedPredictor
from pm_dispatch.features import build_features
from pm_dispatch.golden import build_scenarios, run_golden
from pm_dispatch.policy import Policy


@pytest.fixture
def scenarios():
    return {s.name: s for s in build_scenarios()}


def test_tools_have_the_four_names_and_type_hints(scenarios):
    tools = build_tools(next(iter(scenarios.values())).env)
    assert [t.__name__ for t in tools] == [
        "get_device_health",
        "estimate_rul",
        "create_work_order",
        "assign_technician",
    ]
    assert all(t.__doc__ and t.__annotations__ for t in tools)


def test_planner_stops_on_unhealthy_status():
    hist = [ToolRecord("get_device_health", {"device_id": "D1"}, {"status": "failed"})]
    assert plan_next(["D1"], hist) is None


def test_planner_does_not_create_when_not_recommended():
    hist = [
        ToolRecord("get_device_health", {"device_id": "D1"}, {"status": "ok"}),
        ToolRecord(
            "estimate_rul", {"device_id": "D1"}, {"status": "ok", "dispatch_recommended": False}
        ),
    ]
    assert plan_next(["D1"], hist) is None


def test_direct_run_creates_a_p1_order_for_an_imminent_failure(scenarios):
    sc = scenarios["battery_imminent_p1"]
    records = run_direct(sc.env, sc.device_ids)
    assert [r.name for r in records] == [
        "get_device_health",
        "estimate_rul",
        "create_work_order",
        "assign_technician",
    ]
    order = next(iter(sc.env.scheduler.orders.values()))
    assert (order.priority, order.skill, order.state) == ("P1", "electrical", "assigned")


def test_adk_offline_matches_direct_trace_exactly():
    direct = {s.name: run_direct(s.env, s.device_ids) for s in build_scenarios()}
    adk = {s.name: run_adk(s.env, s.device_ids, offline=True) for s in build_scenarios()}
    for name, records in direct.items():
        assert [(r.name, r.args) for r in records] == [
            (r.name, r.args) for r in adk[name].records
        ], name
    assert "Created 1 work order" in adk["battery_imminent_p1"].final_text


def test_golden_scenarios_all_pass_both_runners():
    for use_adk in (False, True):
        report = run_golden(use_adk=use_adk)
        assert report["scenarios"] == 9
        assert report["scenarios_passed"] == 9
        assert report["tool_calls_correct"] == report["tool_calls_expected"]


def test_golden_scoring_catches_a_wrong_trace(scenarios):
    from pm_dispatch.golden import score

    sc = scenarios["battery_imminent_p1"]
    records = run_direct(sc.env, sc.device_ids)
    assert score(sc, records).passed
    assert not score(sc, records[:-1]).passed
    wrong = list(records)
    wrong[2] = ToolRecord(
        "create_work_order", {**records[2].args, "priority": "P3"}, records[2].result
    )
    assert not score(sc, wrong).passed


def test_agent_uses_offline_model_without_a_key(monkeypatch, scenarios):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    agent = build_adk_agent(next(iter(scenarios.values())).env)
    assert isinstance(agent.model, PlannerLlm)
    assert len(agent.tools) == 4


def test_agent_uses_gemini_when_a_key_is_configured(monkeypatch, scenarios):
    monkeypatch.setenv("GOOGLE_API_KEY", "not-a-real-key")
    agent = build_adk_agent(next(iter(scenarios.values())).env)
    assert isinstance(agent.model, str) and agent.model.startswith("gemini")


def test_env_guards(scenarios):
    env = scenarios["battery_imminent_p1"].env
    assert (
        env.create_work_order("D0001", "URGENT", "network", "x", 3.0)["error"] == "invalid_priority"
    )
    assert env.create_work_order("D0001", "P1", "plumbing", "x", 3.0)["error"] == "invalid_skill"
    assert env.create_work_order("NOPE", "P1", "network", "x", 3.0)["error"] == "unknown_device"
    assert env.assign_technician("WO-404")["error"] == "unknown_work_order"
    dev = scenarios["battery_imminent_p1"].device_ids[0]
    first = env.create_work_order(dev, "P1", "electrical", "x", 3.0)
    again = env.create_work_order(dev, "P1", "electrical", "x", 3.0)
    assert first["status"] == "created" and again["status"] == "duplicate"


def test_agent_matches_policy_on_a_real_day(small_experiment):
    """On a given day the agent opens orders for exactly the devices the policy flags."""
    from pm_dispatch.env import ModelPredictor, risk_ranked_devices

    exp = small_experiment
    day = 260
    feats = exp.features
    pred = ModelPredictor(exp.model, feats[feats["day"] == day], exp.policy.horizon_days)
    env = DispatchEnv(
        exp.fleet.devices, exp.fleet.telemetry, feats, pred, Scheduler(), exp.policy, day
    )
    ids = risk_ranked_devices(env, 25)
    run_direct(env, ids)
    flagged = {d for d in ids if exp.policy.should_dispatch(pred.estimate(d, day)[1])}
    assert {o.device_id for o in env.scheduler.orders.values()} == flagged
    assert all(o.state == "assigned" for o in env.scheduler.orders.values())


def test_health_reports_failed_devices():
    from pm_dispatch.synthetic import FleetConfig, generate_fleet

    fleet = generate_fleet(FleetConfig(n_devices=30, seed=1))
    feats = build_features(fleet.telemetry, fleet.config.horizon_days)
    dead = fleet.devices[fleet.devices["fail_day"] < 200].iloc[0]
    env = DispatchEnv(
        fleet.devices, fleet.telemetry, feats, FixedPredictor({}), Scheduler(), Policy(), 250
    )
    h = env.get_device_health(dead.device_id)
    assert h["status"] == "failed" and h["last_seen_day"] == dead.fail_day - 1
