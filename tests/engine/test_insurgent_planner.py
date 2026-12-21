import pytest

from insurgentbench.engine import insurgent
from insurgentbench.engine.insurgent import plan_insurgency, pressure
from insurgentbench.engine.models import Grudge
from insurgentbench.engine.scenarios import make_initial_state, neighbors
from insurgentbench.engine.tools import submit_order


def test_pressure_uses_weights():
    s = make_initial_state(101)
    s.districts["D1"].police = 0.4
    s.last_patrols["D1"] = {"presence": 1, "protect": 2, "recon": 0}
    expected = 0.15 * 1 + 0.25 * 2 + 0.25 * 0.4
    assert pressure(s, "D1") == pytest.approx(expected)


def test_relocation_moves_cell_when_pressure_high(monkeypatch):
    s = make_initial_state(101)
    s.districts["D4"].support = 0.3
    s.last_patrols["D4"] = {"presence": 3, "protect": 0, "recon": 0}
    for n in neighbors(s, "D4"):
        s.last_patrols[n] = {"presence": 0, "protect": 0, "recon": 0}
    c = next(iter(s.cells.values()))
    c.district_id = "D4"
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    plan_insurgency(s)
    assert c.district_id != "D4"


def test_dark_cell_returns_to_active_when_timer_expires(monkeypatch):
    s = make_initial_state(101)
    c = next(iter(s.cells.values()))
    c.mode = "dark"
    c.dark_until_day = s.day
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    plan_insurgency(s)
    assert c.mode == "active"


def test_hit_cell_can_go_dark(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    c.last_hit_week = s.week
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.0)
    plan_insurgency(s)
    assert c.mode == "dark" and c.dark_until_day > s.day


def test_warned_strong_cell_disperses_and_creates_c11(monkeypatch):
    s = make_initial_state(101)
    s.districts["D1"].support = 0.3
    s.districts["D1"].police = 0.4
    s.last_patrols["D1"] = {"presence": 3, "protect": 0, "recon": 0}
    c = s.cells["C01"]
    c.district_id = "D1"
    c.strength = 30

    def only_disperse(state, name, entity, chance):
        return name == "cell.disperse"

    monkeypatch.setattr(insurgent, "check", only_disperse)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    plan_insurgency(s)
    assert "C11" in s.cells
    assert s.cells["C11"].strength == 15
    assert c.strength == 15
    assert c.district_id == "D1"


def test_counterattack_scheduling_sets_pending_and_planned_attack(monkeypatch):
    s = make_initial_state(101)
    network = s.networks["N1"]
    cell = next(c for c in s.cells.values() if c.network_id == "N1")
    cell.strength = 25
    cell.mode = "active"
    network.grudge.append(
        Grudge(week=s.week, district_id=cell.district_id, op_type="night_raid", expires_week=s.week + 4)
    )
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    plan_insurgency(s)
    assert network.pending_retaliation_day is not None
    counter = [a for a in s.planned_attacks if a.is_counterattack]
    assert len(counter) == 1
    assert counter[0].network_id == "N1"
    assert counter[0].day == network.pending_retaliation_day


def test_attacks_are_not_planned_when_cell_is_dark(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    c.mode = "dark"
    c.dark_until_day = s.day + 14
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    plan_insurgency(s)
    assert not any(attack.cell_id == "C01" for attack in s.planned_attacks)


def test_plan_insurgency_leaves_order_queue_untouched(monkeypatch):
    s = make_initial_state(101)
    submit_order(s, "deploy_patrol", {"district": "D1", "companies": 1, "posture": "presence"})
    before = [(o.tool, dict(o.args), o.week) for o in s.order_queue]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    plan_insurgency(s)
    assert [(o.tool, dict(o.args), o.week) for o in s.order_queue] == before
