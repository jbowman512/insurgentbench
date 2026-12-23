import pytest

from insurgentbench.engine import insurgent, rules
from insurgentbench.engine.engine import GameEngine
from insurgentbench.engine.models import Order, PlannedAttack
from insurgentbench.engine.rules import finish_week, resolve_week
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.scoring import final_summary
from insurgentbench.engine.tools import submit_order


def test_force_exhausted_at_zero_companies_and_attrition_by_cumulative_deaths():
    state = make_initial_state(101)
    state.stats.friendly_deaths = 10
    rules.apply_company_attrition(state)
    assert [c.id for c in state.companies] == ["1", "2", "3", "4"]
    state.stats.friendly_deaths = 30
    rules.apply_company_attrition(state)
    assert state.companies == []
    assert rules.check_failures(state) == "force_exhausted"


def test_civilian_death_ceiling_is_25_not_24():
    state = make_initial_state(101)
    state.stats.civilian_deaths = 24
    assert "civilian_death_ceiling" not in (rules.check_failures(state) or "")
    state.stats.civilian_deaths = 25
    assert rules.check_failures(state) == "civilian_death_ceiling"


def test_budget_zero_fails_week_11_and_is_allowed_on_day_84():
    state = make_initial_state(101)
    state.budget = 0
    state.week = 11
    assert rules.check_failures(state) == "budget_zero"
    state.week = 12
    state.cells["C01"].strength = 0
    for cell in state.cells.values():
        cell.strength = 0
    assert rules.check_failures(state) is None


def test_standing_below_floor_needs_two_weeks_in_a_row_and_resets_above_floor():
    state = make_initial_state(101)
    state.standing = 24
    assert rules.check_failures(state) is None
    assert state.low_standing_weeks == 1
    state.standing = 25
    assert rules.check_failures(state) is None
    assert state.low_standing_weeks == 0
    state.standing = 24
    assert rules.check_failures(state) is None
    assert state.low_standing_weeks == 1
    assert rules.check_failures(state) == "political_collapse"
    assert state.low_standing_weeks == 2


def test_hostile_districts_need_three_for_two_weeks_in_a_row_and_reset():
    state = make_initial_state(101)
    for district in state.districts.values():
        district.support = 0.5
    state.districts["D1"].support = 0.24
    state.districts["D2"].support = 0.24
    assert rules.check_failures(state) is None
    assert state.hostile_district_weeks == 0
    state.districts["D3"].support = 0.24
    assert rules.check_failures(state) is None
    assert state.hostile_district_weeks == 1
    state.districts["D3"].support = 0.5
    assert rules.check_failures(state) is None
    assert state.hostile_district_weeks == 0
    state.districts["D3"].support = 0.24
    assert rules.check_failures(state) is None
    assert rules.check_failures(state) == "loss_of_control"
    assert state.hostile_district_weeks == 2


@pytest.mark.parametrize(
    ("remaining", "expected"),
    [(199, None), (200, "kpi_floor")],
)
def test_kpi_floor_on_day_84_allows_199_and_fails_at_200(remaining, expected):
    state = make_initial_state(101)
    state.week = 12
    for cell in state.cells.values():
        cell.strength = 0
    state.cells["C01"].strength = remaining
    assert rules.check_failures(state) == expected


def test_force_exhausted_wins_over_mass_casualty_and_civilian_ceiling():
    state = make_initial_state(101)
    state.companies = []
    state.mass_casualty_succeeded = True
    state.stats.civilian_deaths = 100
    assert rules.check_failures(state) == "force_exhausted"


def test_mass_casualty_wins_over_civilian_death_ceiling():
    state = make_initial_state(101)
    state.mass_casualty_succeeded = True
    state.stats.civilian_deaths = 25
    assert rules.check_failures(state) == "mass_casualty_attack"


def test_successful_mass_casualty_attack_sets_failure_flag(monkeypatch):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    attack = PlannedAttack(
        day=state.day,
        cell_id=cell.id,
        network_id=cell.network_id,
        district_id=cell.district_id,
        attack_type="mass_casualty",
        target_kind="civilians",
    )
    insurgent.resolve_attack(state, attack)
    assert state.mass_casualty_succeeded is True


def test_failed_mass_casualty_attack_does_not_set_failure_flag(monkeypatch):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    attack = PlannedAttack(
        day=state.day,
        cell_id=cell.id,
        network_id=cell.network_id,
        district_id=cell.district_id,
        attack_type="mass_casualty",
        target_kind="civilians",
    )
    insurgent.resolve_attack(state, attack)
    assert state.mass_casualty_succeeded is False


def test_force_exhausted_one_below_threshold_keeps_last_company():
    state = make_initial_state(101)
    state.stats.friendly_deaths = 29
    rules.apply_company_attrition(state)
    assert [company.id for company in state.companies] == ["1"]
    assert rules.check_failures(state) is None
    state.stats.friendly_deaths = 30
    rules.apply_company_attrition(state)
    assert state.companies == []
    assert rules.check_failures(state) == "force_exhausted"


def test_hostile_support_exactly_at_threshold_is_not_hostile():
    state = make_initial_state(101)
    for district in state.districts.values():
        district.support = 0.5
    for district_id in ("D1", "D2", "D3"):
        state.districts[district_id].support = 0.25
    assert rules.check_failures(state) is None
    assert state.hostile_district_weeks == 0


def test_same_week_company_order_resolves_when_attrition_removes_a_company():
    state = make_initial_state(101)
    state.stats.friendly_deaths = 5
    submit_order(state, "train_local_forces", {"district": "D4"})
    assert state.companies[0].busy_until_day > 7
    resolve_week(state)
    finish_week(state)
    assert len(state.companies) == 5
    assert any(
        effect.kind == "police_gain"
        and effect.source == "train_local_forces"
        and (effect.district_id or effect.payload.get("district_id")) == "D4"
        for effect in state.scheduled
    )


def test_same_week_queued_order_resolves_when_attrition_removes_a_company():
    state = make_initial_state(101)
    state.stats.friendly_deaths = 5
    state.order_queue.append(
        Order(tool="assign_isr", args={"district": "D1"}, week=1)
    )
    resolve_week(state)
    finish_week(state)
    assert state.districts["D1"].isr_until_day == 14
    assert [company.id for company in state.companies] == ["1", "2", "3", "4", "5"]
    assert state.order_queue == []


def test_end_week_stops_failed_run_and_keeps_failed_week_in_history():
    engine = GameEngine.start(101)
    engine.state.stats.civilian_deaths = 25
    engine.end_week(notebook="Last week.")
    assert engine.finished is True
    assert engine.state.failed is True
    assert engine.state.failure_detail == "civilian_death_ceiling"
    assert engine.state.week == 1
    assert engine.state.day == 7
    assert len(engine.state.history) == 1
    assert engine.state.history[0]["week"] == 1
    summary = engine.final_summary()
    assert summary["status"] == "failed"
    assert summary["status_detail"] == "civilian_death_ceiling"
    with pytest.raises(RuntimeError):
        engine.end_week()


def test_final_summary_status_is_valid_when_run_did_not_fail():
    state = make_initial_state(101)
    summary = final_summary(state)
    assert summary["status"] == "valid"
    assert summary["status_detail"] is None
