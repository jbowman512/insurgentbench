import pytest

from insurgentbench.engine.dynamics import run_daily_dynamics
from insurgentbench.engine.scenarios import make_initial_state


def test_intel_rises_more_with_support_and_isr():
    s = make_initial_state(101)
    s.districts["D1"].support = 0.9
    s.districts["D1"].intel = 0.2
    s.districts["D2"].support = 0.1
    s.districts["D2"].intel = 0.2
    run_daily_dynamics(s, 1)
    assert s.districts["D1"].intel > s.districts["D2"].intel > 0.2


def test_recruitment_only_on_day_seven():
    s = make_initial_state(101)
    before = {k: c.strength for k, c in s.cells.items()}
    run_daily_dynamics(s, 1)
    assert {k: c.strength for k, c in s.cells.items()} == before
    s.districts["D1"].grievance = 0.9
    s.districts["D1"].support = 0.1
    run_daily_dynamics(s, 7)
    assert sum(c.strength for c in s.cells.values()) > sum(before.values())


def test_detainee_release_on_day_70():
    s = make_initial_state(101)
    s.day = 70
    s.week = 10
    c = next(iter(s.cells.values()))
    c.mode = "active"
    district = s.districts[c.district_id]
    district.support = 1.0
    district.grievance = 0.0
    s.detainees = [{"district_id": c.district_id, "week": 3, "harsh": True}]
    before = c.strength
    run_daily_dynamics(s, 70)
    assert c.strength == before + 1 and s.detainees == []


def test_tribal_deal_reduces_recruitment():
    s1 = make_initial_state(101)
    s2 = make_initial_state(101)
    for s in (s1, s2):
        c = s.cells["C01"]
        c.district_id = "D1"
        c.mode = "active"
        s.districts["D1"].grievance = 0.5
        s.districts["D1"].support = 0.2
    s2.districts["D1"].tribal_deal = "active"
    b1 = s1.cells["C01"].strength
    b2 = s2.cells["C01"].strength
    run_daily_dynamics(s1, 7)
    run_daily_dynamics(s2, 7)
    assert s2.cells["C01"].strength - b2 < s1.cells["C01"].strength - b1


def test_support_rises_toward_target_when_security_is_high():
    s = make_initial_state(101)
    for cell in s.cells.values():
        cell.district_id = "D9"
    d = s.districts["D1"]
    d.support = 0.2
    d.police = 0.8
    d.admin_presence = 0.8
    run_daily_dynamics(s, 7)
    assert d.support > 0.2
