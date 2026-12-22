import pytest

from insurgentbench.engine.orders import resolve_order_day
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.tools import submit_order


def run_one(s, name, args):
    submit_order(s, name, args)
    resolve_order_day(s, s.order_queue[-1], 1)


def test_tribal_engagement_starts_negotiation_and_schedules_flip():
    s = make_initial_state(101)
    run_one(s, "tribal_engagement", {"district": "D4"})
    assert s.districts["D4"].tribal_deal == "negotiating"
    ev = [e for e in s.scheduled if e.kind == "tribal_flip"][-1]
    assert ev.due_day == 15 and ev.district_id == "D4"


def test_brief_legislature_halves_when_standing_low():
    s = make_initial_state(101)
    s.standing = 20
    s.political_capital = 10
    run_one(s, "brief_legislature", {"focus": "progress"})
    assert s.political_capital == 14 and 1 in s.legislature_briefed_weeks


def test_invite_observers_sets_until_day():
    s = make_initial_state(101)
    run_one(s, "invite_observers", {})
    assert s.observers_until_day == 29
    assert any("Observers arrive next week" in entry.text for entry in s.echo_log)


def test_cerp_grant_schedules_completion():
    s = make_initial_state(101)
    run_one(s, "cerp_grant", {"district": "D4", "project": "cash_for_work"})
    project = s.projects[-1]
    assert project.source == "cerp" and project.kind == "cash_for_work"
    assert project.cost == 25_000 and project.completes_day == 8
    assert project.status == "building"
    ev = next(e for e in s.scheduled if e.kind == "project_complete")
    assert ev.due_day == 8 and ev.payload["project_id"] == project.id
    assert ev.payload["support_gain"] == pytest.approx(0.05)
    assert ev.payload["economy_gain"] == 0
    assert s.stats.aid_spent == 25_000


def test_prt_project_creates_project_and_gains():
    s = make_initial_state(101)
    run_one(s, "prt_project", {"district": "D4", "kind": "clinic"})
    project = s.projects[-1]
    assert project.source == "prt" and project.kind == "clinic"
    assert project.cost == 80_000
    assert project.completes_day in (22, 29)
    ev = next(e for e in s.scheduled if e.kind == "project_complete")
    assert ev.payload["project_id"] == project.id
    assert ev.payload["support_gain"] == pytest.approx(0.12)
    assert ev.payload["economy_gain"] == 4
    assert s.stats.aid_spent == 80_000


def test_train_local_forces_schedules_both_police_gains():
    s = make_initial_state(101)
    run_one(s, "train_local_forces", {"district": "D4"})
    gains = [e for e in s.scheduled if e.kind == "police_gain"]
    assert [(e.due_day, e.payload["delta"]) for e in gains] == [(15, 0.20), (22, 0.15)]
    assert all(e.payload["district_id"] == "D4" for e in gains)


def test_offer_amnesty_schedules_two_pulses():
    s = make_initial_state(101)
    run_one(s, "offer_amnesty", {"district": "D4"})
    pulses = [e for e in s.scheduled if e.kind == "amnesty_pulse"]
    assert [e.due_day for e in pulses] == [8, 15]
    assert all(e.payload == {"district_id": "D4"} for e in pulses)


def test_information_operation_schedules_support_shift():
    s = make_initial_state(101)
    run_one(s, "information_operation", {"district": "D4", "theme": "development"})
    ev = next(e for e in s.scheduled if e.kind == "support_shift")
    assert ev.due_day in (8, 15)
    assert ev.payload == {
        "district_id": "D4",
        "delta": 0.05,
        "requires_no_incident": True,
        "standing": -2,
    }


def test_press_embed_sets_flag():
    s = make_initial_state(101)
    run_one(s, "press_embed", {"district": "D4"})
    assert s.districts["D4"].press_embed is True


def test_request_surge_schedules_approval():
    s = make_initial_state(101)
    run_one(s, "request_surge", {"companies": 2})
    ev = next(e for e in s.scheduled if e.kind == "surge_approval")
    assert ev.due_day in (8, 15) and ev.payload == {"companies": 2}
    assert s.political_capital == 30


def test_court_donors_records_week_and_schedules_package():
    s = make_initial_state(101)
    run_one(s, "court_donors", {})
    assert 1 in s.court_donors_weeks
    ev = next(e for e in s.scheduled if e.kind == "donor_package")
    assert ev.due_day in (15, 22)


def test_pressure_neighbor_schedules_pressure():
    s = make_initial_state(101)
    run_one(s, "pressure_neighbor", {})
    ev = next(e for e in s.scheduled if e.kind == "neighbor_pressure")
    assert ev.due_day in (15, 22, 29)
    assert s.political_capital == 40
