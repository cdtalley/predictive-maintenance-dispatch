import pytest

from pm_dispatch.dispatch import Scheduler, Technician, default_technicians


def make_order(s: Scheduler, device: str, skill: str):
    return s.create(device, "P2", skill, 10.0, "test", day=10)


def test_prefers_a_local_qualified_technician():
    s = Scheduler()
    wo = make_order(s, "D1", "network")
    res = s.assign(wo.work_order_id, "north", as_of_day=10)
    assert res["status"] == "assigned"
    assert res["technician_region"] == "north" and not res["out_of_region"]
    assert res["scheduled_day"] == 11


def test_routes_out_of_region_when_nobody_local_has_the_skill():
    s = Scheduler()
    wo = make_order(s, "D1", "network")
    res = s.assign(wo.work_order_id, "west", as_of_day=10)
    assert res["out_of_region"] and res["technician_region"] != "west"
    assert res["scheduled_day"] == 12  # next day slot plus one travel day


def test_skill_is_never_violated():
    s = Scheduler()
    for i in range(30):
        wo = make_order(s, f"D{i}", "mechanical")
        res = s.assign(wo.work_order_id, "east", as_of_day=10)
        tech = next(t for t in s.technicians if t.tech_id == res["technician_id"])
        assert "mechanical" in tech.skills


def test_capacity_pushes_work_to_later_days():
    solo = [Technician("X1", "north", frozenset({"electrical"}), daily_capacity=2)]
    s = Scheduler(solo)
    days = []
    for i in range(5):
        wo = make_order(s, f"D{i}", "electrical")
        days.append(s.assign(wo.work_order_id, "north", as_of_day=10)["scheduled_day"])
    assert days == [11, 11, 12, 12, 13]


def test_travel_penalty_loses_to_a_long_local_queue():
    techs = [
        Technician("L1", "north", frozenset({"electrical"}), daily_capacity=1),
        Technician("R1", "south", frozenset({"electrical"}), daily_capacity=1),
    ]
    s = Scheduler(techs)
    results = [
        s.assign(make_order(s, f"A{i}", "electrical").work_order_id, "north", 10) for i in range(3)
    ]
    # Local queue costs 0, 1, then 2 days; the out-of-region option costs 1.5 flat.
    assert [r["technician_id"] for r in results] == ["L1", "L1", "R1"]
    assert results[2]["out_of_region"] and results[2]["scheduled_day"] == 12


def test_no_qualified_technician_is_an_error_not_a_crash():
    s = Scheduler([Technician("X", "north", frozenset({"mechanical"}))])
    wo = make_order(s, "D1", "network")
    assert s.assign(wo.work_order_id, "north", 10)["error"] == "no_technician_with_skill"


def test_validation_and_reassignment_guard():
    s = Scheduler()
    with pytest.raises(ValueError):
        s.create("D1", "P9", "network", 5.0, "x", 1)
    with pytest.raises(ValueError):
        s.create("D1", "P1", "plumbing", 5.0, "x", 1)
    wo = make_order(s, "D1", "network")
    s.assign(wo.work_order_id, "north", 10)
    assert s.assign(wo.work_order_id, "north", 10)["status"] == "already_assigned"
    assert s.assign("WO-99999", "north", 10)["error"] == "unknown_work_order"


def test_default_roster_has_no_western_network_skill():
    west = [t for t in default_technicians() if t.region == "west"]
    assert all("network" not in t.skills for t in west)
