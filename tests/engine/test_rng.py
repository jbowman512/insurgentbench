import pytest

from insurgentbench.engine.models import District, EchoEntry, GameState, Grudge, Network
from insurgentbench.engine.rng import check, roll
from insurgentbench.engine.state_ops import (
    add_civilian_deaths,
    add_echo,
    add_friendly_deaths,
    add_grudge,
    schedule_effect,
    week_end_day,
)


def test_roll_is_deterministic_and_in_range():
    a = roll(101, 1, 1, "attack", "C01")
    assert a == roll(101, 1, 1, "attack", "C01")
    assert 0.0 <= a < 1.0
    assert a != roll(102, 1, 1, "attack", "C01")


def test_check_logs_audit_entry():
    s = GameState(seed=101)
    assert check(s, "always", "C01", 1.0) is True
    assert check(s, "never", "C01", 0.0) is False
    assert [e.check for e in s.audit_log] == ["always", "never"]


def test_schedule_effect_appends_pending_effect():
    s = GameState(seed=101)
    s.day = 3
    s.week = 2
    e = schedule_effect(s, 17, "deploy_patrol", "build_complete", "D1", {"kind": "checkpoint"}, False)
    assert s.scheduled == [e]
    assert e.due_day == 17
    assert e.source == "deploy_patrol"
    assert e.source_week == 2
    assert e.kind == "build_complete"
    assert e.district_id == "D1"
    assert e.payload == {"kind": "checkpoint"}
    assert e.status == "pending"
    assert e.visible is False


def test_add_echo_uses_current_day_and_week():
    s = GameState(seed=101)
    s.day = 9
    s.week = 2
    add_echo(s, "A thing happened.")
    assert s.echo_log == [EchoEntry(day=9, week=2, text="A thing happened.")]


def _state_with_district_and_network():
    s = GameState(seed=101)
    s.districts["D1"] = District(
        id="D1", name="One", row=0, col=0, terrain="rural", majority_group="lowland",
        population=1000, economy=50.0, support=0.6, grievance=0.3, police=0.2,
        admin_presence=0.5, intel=0.2,
    )
    s.networks["N1"] = Network(
        id="N1", name="Net", kind="rural", commander_quality=0.5,
        funding=0.5, sanctuary=0.4, comms_tier="courier",
    )
    return s


def test_add_grudge_expires_after_four_weeks():
    s = _state_with_district_and_network()
    s.week = 5
    add_grudge(s, "N1", "D1", "night_raid")
    assert s.networks["N1"].grudge == [
        Grudge(week=5, district_id="D1", op_type="night_raid", expires_week=9)
    ]


def test_add_civilian_deaths_updates_state():
    s = _state_with_district_and_network()
    s.week = 4
    s.budget = 500_000
    add_civilian_deaths(s, "D1", 5)
    d = s.districts["D1"]
    assert s.stats.civilian_deaths == 5
    assert d.support == pytest.approx(0.6 - 0.04 * 5)
    assert d.grievance == pytest.approx(0.3 + 0.05 * 5)
    assert s.standing == pytest.approx(50.0 - 1.5 * 5)
    assert d.incident_week == 4


def test_add_friendly_deaths_and_week_end_day():
    s = GameState(seed=101, week=5)
    add_friendly_deaths(s, 2)
    assert s.stats.friendly_deaths == 2
    assert week_end_day(s) == 35
