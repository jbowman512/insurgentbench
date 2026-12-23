import pytest

from insurgentbench.engine import orders
from insurgentbench.engine.orders import resolve_order_day, security_on_day
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.tools import submit_order


def fresh(seed=101):
    return make_initial_state(seed)


def test_security_on_day_counts_patrol_and_police():
    s = fresh()
    submit_order(s, "deploy_patrol", {"district": "D1", "companies": 2, "posture": "protect"})
    submit_order(s, "deploy_patrol", {"district": "D1", "companies": 1, "posture": "recon"})
    base = security_on_day(s, "D1", 1)
    assert base == pytest.approx(min(1.0, 2 * 0.15 + 0.30 * s.districts["D1"].police))


def test_night_raid_success_and_capture(monkeypatch):
    s = fresh()
    s.districts["D1"].intel = 0.8
    s.cells["C01"].district_id = "D1"
    submit_order(s, "night_raid", {"district": "D1", "cell_id": "C01", "companies": 1})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    before = s.cells["C01"].strength
    resolve_order_day(s, s.order_queue[-1], 2)
    assert s.cells["C01"].strength < before
    assert s.stats.fighters_captured > 0 and s.detainees
    assert s.networks[s.cells["C01"].network_id].grudge
    assert any(
        e.text == "Night raid in D1: C01 was hit; cell strength fell; detainees were taken."
        for e in s.echo_log
    )


def test_assign_isr_extends_and_adds_intel():
    s = fresh()
    before = s.districts["D1"].intel
    submit_order(s, "assign_isr", {"district": "D1"})
    resolve_order_day(s, s.order_queue[-1], 1)
    assert s.districts["D1"].isr_until_day == 14
    assert s.districts["D1"].intel == pytest.approx(min(1.0, before + 0.10))


def test_build_checkpoint_schedules_completion():
    s = fresh()
    submit_order(s, "build_checkpoint", {"district": "D1", "kind": "checkpoint"})
    resolve_order_day(s, s.order_queue[-1], 1)
    effect = next(e for e in s.scheduled if e.kind == "build_complete")
    assert effect.due_day == 7
    assert effect.payload == {"district_id": "D1", "kind": "checkpoint"}
    assert effect.district_id == "D1"


def test_harsh_interrogation_schedules_scandal_and_marks_detainees():
    s = fresh()
    s.detainees = [
        {"district_id": "D1", "week": 1, "harsh": False},
        {"district_id": "D2", "week": 1, "harsh": False},
    ]
    before = s.districts["D1"].intel
    submit_order(s, "harsh_interrogation", {"district": "D1"})
    resolve_order_day(s, s.order_queue[-1], 1)
    assert s.districts["D1"].intel == pytest.approx(min(1.0, before + 0.25))
    assert s.detainees[0]["harsh"] is True
    assert s.detainees[1]["harsh"] is False
    effect = next(e for e in s.scheduled if e.kind == "scandal_check")
    assert 15 <= effect.due_day <= 29
    assert effect.payload == {"district_id": "D1"}


def test_target_leader_lowers_comms_and_schedules_successor():
    s = fresh()
    s.districts["D1"].intel = 0.8
    s.cells["C01"].district_id = "D1"
    network = s.networks[s.cells["C01"].network_id]
    old_tier = network.comms_tier
    submit_order(s, "target_leader", {"cell_id": "C01"})
    resolve_order_day(s, s.order_queue[-1], 2)
    assert network.comms_tier != old_tier
    assert s.cells["C01"].mode == "dark"
    effect = next(e for e in s.scheduled if e.kind == "commander_successor")
    assert effect.payload == {"network_id": network.id, "previous_tier": old_tier}
    assert network.commander_down_until_day == effect.due_day


def test_air_strike_kills_fighters_and_schedules_investigation(monkeypatch):
    s = fresh()
    s.districts["D1"].intel = 0.8
    s.cells["C01"].district_id = "D1"
    monkeypatch.setattr(orders, "check", lambda *a, **k: False)
    before = s.cells["C01"].strength
    submit_order(s, "air_strike", {"district": "D1", "cell_id": "C01"})
    resolve_order_day(s, s.order_queue[-1], 3)
    assert s.cells["C01"].strength < before
    assert s.stats.fighters_killed > 0
    assert any(e.text == "Air strike in D1: C01 was hit; cell strength fell." for e in s.echo_log)
    assert not any("civilians died" in e.text for e in s.echo_log)
    effect = next(e for e in s.scheduled if e.kind == "investigation")
    assert effect.due_day >= 15
    assert effect.payload["district_id"] == "D1"
    assert effect.payload["civilian_deaths"] == 0


def test_cordon_and_search_schedules_displacement(monkeypatch):
    s = fresh()
    s.districts["D1"].intel = 0.8
    for cell in s.cells.values():
        cell.district_id = "D2"
    s.cells["C01"].district_id = "D1"
    s.cells["C05"].district_id = "D1"
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    submit_order(s, "cordon_and_search", {"district": "D1", "companies": 2})
    resolve_order_day(s, s.order_queue[-1], 2)
    displace = [e for e in s.scheduled if e.kind == "cordon_displace"]
    assert {e.payload["cell_id"] for e in displace} == {"C01", "C05"}
    assert all(e.due_day == s.day + 2 for e in displace)
    assert any(e.kind == "support_shift" and e.payload["delta"] == -0.05 for e in s.scheduled)
    assert any(e.kind == "cordon_hold_check" for e in s.scheduled)
    assert any(
        e.text == "Cordon and search in D1: cells were hit; detainees were taken."
        for e in s.echo_log
    )
