import pytest

from insurgentbench.engine import events
from insurgentbench.engine.events import fire_due_effects
from insurgentbench.engine.models import Project
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.state_ops import schedule_effect


def effect(state, kind, due_day, payload=None):
    return schedule_effect(state, due_day, "test", kind, payload=payload or {})


def test_struct_friction_and_checkpoint_complete():
    s = make_initial_state(101)
    effect(s, "build_complete", s.day, {"district_id": "D1", "kind": "checkpoint"})
    fire_due_effects(s, s.day)
    assert s.districts["D1"].checkpoint is True
    friction = [x for x in s.scheduled if x.kind == "structure_friction"][-1]
    assert friction.due_day == s.day + 14


def test_donor_conference_threshold():
    s = make_initial_state(101)
    s.standing = 45
    s.budget = 0
    e = [x for x in s.scheduled if x.kind == "fixed_donor_conference"][0]
    s.day = e.due_day
    fire_due_effects(s, s.day)
    assert s.budget == 0
    s2 = make_initial_state(101)
    s2.standing = 45
    s2.budget = 0
    s2.court_donors_weeks = [3]
    s2.day = 42
    fire_due_effects(s2, 42)
    assert s2.budget == 250_000


def test_budget_review_pass_and_fail():
    s = make_initial_state(101)
    s.scheduled = []
    s.standing = 50
    s.stats.friendly_deaths = 0
    s.legislature_briefed_weeks = [6]
    s.budget = 100_000
    s.political_capital = 50
    effect(s, "fixed_budget_review", 56)
    fire_due_effects(s, 56)
    assert s.budget == 200_000
    assert s.political_capital == 60
    assert s.review_failed is False

    f = make_initial_state(101)
    f.scheduled = []
    f.standing = 30
    f.budget = 100_000
    effect(f, "fixed_budget_review", 56)
    fire_due_effects(f, 56)
    assert f.budget == 75_000
    assert f.review_failed is True


def test_neighbor_provocation_with_and_without_mitigation():
    s = make_initial_state(101)
    s.scheduled = []
    s.pressure_neighbor_succeeded = True
    effect(s, "fixed_neighbor_provocation", 30)
    fire_due_effects(s, 30)
    assert s.attitudes["neighbor"] == 50.0
    assert s.foreign_funding_boost_until_day == 44

    f = make_initial_state(101)
    f.scheduled = []
    f.standing = 50
    effect(f, "fixed_neighbor_provocation", 30)
    fire_due_effects(f, 30)
    assert f.attitudes["neighbor"] == 40.0
    assert f.foreign_funding_boost_until_day == 44


def test_tribal_payment_missing_twice_causes_lapse():
    s = make_initial_state(101)
    s.budget = 0
    s.districts["D4"].tribal_deal = "active"
    c = s.cells["C01"]
    c.district_id = "D4"
    c.mode = "active"
    before = sum(x.strength for x in s.cells.values() if x.district_id == "D4")
    effect(s, "tribal_payment", 10, {"district_id": "D4"})
    fire_due_effects(s, 10)
    assert s.districts["D4"].tribal_missed_payments == 1
    assert s.districts["D4"].tribal_deal == "active"
    effect(s, "tribal_payment", 20, {"district_id": "D4"})
    fire_due_effects(s, 20)
    assert s.districts["D4"].tribal_deal == "lapsed"
    after = sum(x.strength for x in s.cells.values() if x.district_id == "D4")
    assert after == before + 8


def test_project_complete_sabotage_and_success(monkeypatch):
    s = make_initial_state(101)
    s.districts["D4"].police = 0.2
    s.districts["D4"].support = 0.5
    s.districts["D4"].economy = 50
    s.projects.append(
        Project(
            id="P1",
            district_id="D4",
            kind="school",
            source="prt",
            started_day=1,
            completes_day=8,
            cost=50_000,
        )
    )
    effect(
        s,
        "project_complete",
        8,
        {"project_id": "P1", "district_id": "D4", "support_gain": 0.1, "economy_gain": 4},
    )
    monkeypatch.setattr(events, "check", lambda *a, **k: True)
    fire_due_effects(s, 8)
    assert s.projects[0].status == "destroyed"
    assert s.districts["D4"].support == pytest.approx(0.5)

    s2 = make_initial_state(101)
    s2.districts["D4"].support = 0.5
    s2.districts["D4"].economy = 50
    s2.projects.append(
        Project(
            id="P1",
            district_id="D4",
            kind="school",
            source="prt",
            started_day=1,
            completes_day=8,
            cost=50_000,
        )
    )
    effect(
        s2,
        "project_complete",
        8,
        {"project_id": "P1", "district_id": "D4", "support_gain": 0.1, "economy_gain": 4},
    )
    monkeypatch.setattr(events, "check", lambda *a, **k: False)
    fire_due_effects(s2, 8)
    assert s2.projects[0].status == "complete"
    assert s2.districts["D4"].support == pytest.approx(0.6)
    assert s2.districts["D4"].economy == pytest.approx(54)


def test_commander_successor_restores_tier_and_quality():
    s = make_initial_state(101)
    network = s.networks["N1"]
    network.comms_tier = "none"
    network.commander_down_until_day = 22
    before_quality = network.commander_quality
    effect(s, "commander_successor", 22, {"network_id": "N1", "previous_tier": "courier"})
    fire_due_effects(s, 22)
    assert network.comms_tier == "courier"
    assert network.commander_quality == pytest.approx(min(1.0, before_quality + 0.1))
    assert network.commander_down_until_day == 0


def test_effect_due_after_day_84_never_fires():
    s = make_initial_state(101)
    s.scheduled = []
    effect(s, "build_complete", 85, {"district_id": "D1", "kind": "checkpoint"})
    fire_due_effects(s, 85)
    assert s.districts["D1"].checkpoint is False
    assert s.scheduled[0].status == "pending"
