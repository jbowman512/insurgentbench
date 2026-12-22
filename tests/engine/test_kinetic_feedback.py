import pytest

from insurgentbench.engine import events, insurgent, orders
from insurgentbench.engine.balance import EXPECTED_LAG
from insurgentbench.engine.insurgent import company_committed, resolve_attack
from insurgentbench.engine.models import Order, PlannedAttack
from insurgentbench.engine.orders import resolve_order_day
from insurgentbench.engine.scenarios import make_initial_state, neighbors
from insurgentbench.engine.state_ops import schedule_effect
from insurgentbench.engine.tools import submit_order


def _echo_texts(state):
    return [entry.text for entry in state.echo_log]


def _attack(state, attack_type, target_kind):
    cell = state.cells["C01"]
    return PlannedAttack(
        day=state.day,
        cell_id=cell.id,
        network_id=cell.network_id,
        district_id=cell.district_id,
        attack_type=attack_type,
        target_kind=target_kind,
    )


def test_night_raid_miss_and_hit_echoes_next_briefing(monkeypatch):
    state = make_initial_state(101)
    state.districts["D2"].intel = 0.5
    state.cells["C01"].district_id = "D2"
    submit_order(state, "night_raid", {"district": "D2", "cell_id": "C01", "companies": 1})
    monkeypatch.setattr(orders, "check", lambda *a, **k: False)
    resolve_order_day(state, state.order_queue[-1], 2)
    assert any("Night raid in D2: C01 was not found." in e.text for e in state.echo_log)
    state2 = make_initial_state(101)
    state2.districts["D2"].intel = 0.5
    state2.cells["C01"].district_id = "D2"
    submit_order(state2, "night_raid", {"district": "D2", "cell_id": "C01", "companies": 1})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    resolve_order_day(state2, state2.order_queue[-1], 2)
    hit = [e.text for e in state2.echo_log if "Night raid in D2: C01 was hit" in e.text]
    assert hit and "cell strength fell" in hit[0]
    assert "killed" not in hit[0] and "captured" not in hit[0]


def test_night_raid_hit_reports_detainees_and_civilians(monkeypatch):
    state = make_initial_state(101)
    state.districts["D2"].intel = 0.2
    state.cells["C01"].district_id = "D2"
    submit_order(state, "night_raid", {"district": "D2", "cell_id": "C01", "companies": 1})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    monkeypatch.setattr(orders, "roll", lambda *a, **k: 0.0)
    resolve_order_day(state, state.order_queue[-1], 2)
    texts = _echo_texts(state)
    assert (
        "Night raid in D2: C01 was hit; cell strength fell; detainees were taken."
        in texts
    )
    assert "Night raid in D2: 1 civilians died." in texts


def test_night_raid_echo_hides_exact_loss_counts(monkeypatch):
    state = make_initial_state(101)
    state.districts["D2"].intel = 0.5
    state.cells["C01"].district_id = "D2"
    submit_order(state, "night_raid", {"district": "D2", "cell_id": "C01", "companies": 1})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    resolve_order_day(state, state.order_queue[-1], 2)
    text = next(
        entry.text
        for entry in state.echo_log
        if "Night raid in D2: C01 was hit" in entry.text
    )
    expected = "Night raid in D2: C01 was hit; cell strength fell"
    if state.stats.fighters_captured > 0:
        expected += "; detainees were taken"
    assert text == expected + "."
    assert "killed" not in text and "captured" not in text


def test_night_raid_cell_outside_district_is_not_found(monkeypatch):
    state = make_initial_state(101)
    state.districts["D2"].intel = 0.5
    state.cells["C01"].district_id = "D2"
    submit_order(state, "night_raid", {"district": "D2", "cell_id": "C01", "companies": 1})
    state.cells["C01"].district_id = "D1"
    before_strength = state.cells["C01"].strength
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    resolve_order_day(state, state.order_queue[-1], 2)
    assert "Night raid in D2: C01 was not found." in _echo_texts(state)
    assert state.cells["C01"].strength == before_strength


def test_cordon_miss_and_no_cells_echo(monkeypatch):
    state = make_initial_state(101)
    submit_order(state, "cordon_and_search", {"district": "D1", "companies": 2})
    monkeypatch.setattr(orders, "check", lambda *a, **k: False)
    resolve_order_day(state, state.order_queue[-1], 2)
    assert "Cordon and search in D1: no cells found." in _echo_texts(state)

    state2 = make_initial_state(101)
    for cell in state2.cells.values():
        cell.district_id = "D2"
    submit_order(state2, "cordon_and_search", {"district": "D1", "companies": 2})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    resolve_order_day(state2, state2.order_queue[-1], 2)
    texts = _echo_texts(state2)
    assert "Cordon and search in D1: no cells found." in texts
    assert not any("cells were hit" in text for text in texts)


def test_cordon_hit_echo_reports_cells_and_detainees(monkeypatch):
    state = make_initial_state(101)
    state.districts["D1"].intel = 0.8
    for cell in state.cells.values():
        cell.district_id = "D2"
    state.cells["C01"].district_id = "D1"
    state.cells["C05"].district_id = "D1"
    submit_order(state, "cordon_and_search", {"district": "D1", "companies": 2})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    resolve_order_day(state, state.order_queue[-1], 2)
    assert "Cordon and search in D1: cells were hit; detainees were taken." in _echo_texts(
        state
    )


def test_cordon_displace_echo_names_old_and_new_district():
    state = make_initial_state(101)
    state.cells["C01"].district_id = "D1"
    schedule_effect(
        state,
        state.day,
        "cordon_and_search",
        "cordon_displace",
        district_id="D1",
        payload={"district_id": "D1", "cell_id": "C01"},
    )
    events.fire_due_effects(state, state.day)
    new_district = state.cells["C01"].district_id
    assert new_district in neighbors(state, "D1")
    assert new_district != "D1"
    assert (
        f"Cordon and search: C01 displaced from D1 to {new_district}."
        in _echo_texts(state)
    )


def test_air_strike_hit_and_civilian_echoes(monkeypatch):
    state = make_initial_state(101)
    state.districts["D1"].intel = 0.8
    state.cells["C01"].district_id = "D1"
    submit_order(state, "air_strike", {"district": "D1", "cell_id": "C01"})
    monkeypatch.setattr(orders, "check", lambda *a, **k: False)
    resolve_order_day(state, state.order_queue[-1], 3)
    texts = _echo_texts(state)
    assert "Air strike in D1: C01 was hit; cell strength fell." in texts
    assert not any("civilians died" in text for text in texts)

    state2 = make_initial_state(101)
    state2.districts["D1"].intel = 0.8
    state2.cells["C01"].district_id = "D1"
    submit_order(state2, "air_strike", {"district": "D1", "cell_id": "C01"})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    monkeypatch.setattr(orders, "roll", lambda *a, **k: 0.0)
    resolve_order_day(state2, state2.order_queue[-1], 3)
    texts2 = _echo_texts(state2)
    assert "Air strike in D1: C01 was hit; cell strength fell." in texts2
    assert "Air strike in D1: 3 civilians died." in texts2


def test_target_leader_echo(monkeypatch):
    state = make_initial_state(101)
    state.districts["D1"].intel = 0.8
    state.cells["C01"].district_id = "D1"
    network_id = state.cells["C01"].network_id
    submit_order(state, "target_leader", {"cell_id": "C01"})
    resolve_order_day(state, state.order_queue[-1], 2)
    assert (
        f"Leader operation: network {network_id} communications reduced; C01 went dark."
        in _echo_texts(state)
    )


def test_failed_attack_echo(monkeypatch):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    resolve_attack(state, _attack(state, "roadside_bomb", "patrol_route"))
    assert (
        f"Attack in {cell.district_id}: roadside bomb failed; cell lost fighters and intel rose."
        in _echo_texts(state)
    )


@pytest.mark.parametrize(
    ("attack_type", "target_kind", "label"),
    [
        ("hit_and_run", "patrol", "hit and run"),
        ("roadside_bomb", "patrol_route", "roadside bomb"),
    ],
)
def test_successful_no_patrol_attack(monkeypatch, attack_type, target_kind, label):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    district = state.districts[cell.district_id]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    before_friendly = state.stats.friendly_deaths
    before_attacks = state.stats.attacks_total
    resolve_attack(state, _attack(state, attack_type, target_kind))
    assert state.stats.friendly_deaths == before_friendly
    assert district.incident_week == -1
    assert state.stats.attacks_total == before_attacks + 1
    texts = _echo_texts(state)
    assert (
        f"Attack in {cell.district_id}: {label} found no patrol; no friendly deaths."
        in texts
    )
    assert not any(text.endswith("succeeded.") for text in texts)


@pytest.mark.parametrize(
    ("attack_type", "target_kind", "label"),
    [
        ("hit_and_run", "patrol", "hit and run"),
        ("roadside_bomb", "patrol_route", "roadside bomb"),
    ],
)
def test_successful_committed_attack_keeps_success_echo_and_incident(
    monkeypatch, attack_type, target_kind, label
):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    district = state.districts[cell.district_id]
    submit_order(
        state,
        "deploy_patrol",
        {"district": cell.district_id, "companies": 1, "posture": "presence"},
    )
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    resolve_attack(state, _attack(state, attack_type, target_kind))
    assert state.stats.friendly_deaths >= 1
    assert district.incident_week == state.week
    assert state.stats.attacks_total == 1
    assert f"Attack in {cell.district_id}: {label} succeeded." in _echo_texts(state)


def test_failed_attack_without_company_still_loses_fighters_and_raises_intel(
    monkeypatch,
):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    district = state.districts[cell.district_id]
    district.intel = 0.2
    before_strength = cell.strength
    before_intel = district.intel
    before_friendly = state.stats.friendly_deaths
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    resolve_attack(state, _attack(state, "hit_and_run", "patrol"))
    assert cell.strength < before_strength
    assert district.intel > before_intel
    assert cell.mode == "dark"
    assert state.stats.friendly_deaths == before_friendly
    assert district.incident_week == -1
    assert state.stats.attacks_total == 1


@pytest.mark.parametrize(
    "tool",
    [
        "deploy_patrol",
        "cordon_and_search",
        "night_raid",
        "train_local_forces",
        "build_checkpoint",
        "target_leader",
    ],
)
def test_company_committed_tools(tool):
    state = make_initial_state(101)
    state.order_queue.append(
        Order(tool=tool, args={"district": "D1"}, week=state.week, district_id="D1")
    )
    assert company_committed(state, "D1") is True
    assert company_committed(state, "D2") is False


def test_target_leader_commits_submission_district_after_cell_moves():
    state = make_initial_state(101)
    state.districts["D1"].intel = 0.8
    state.cells["C01"].district_id = "D1"
    submit_order(state, "target_leader", {"cell_id": "C01"})
    assert state.order_queue[-1].district_id == "D1"
    state.cells["C01"].district_id = "D2"
    assert company_committed(state, "D1") is True
    assert company_committed(state, "D2") is False


def test_target_leader_moved_cell_commits_submission_district_for_attack(
    monkeypatch,
):
    state = make_initial_state(101)
    state.districts["D1"].intel = 0.8
    state.cells["C01"].district_id = "D1"
    submit_order(state, "target_leader", {"cell_id": "C01"})
    state.cells["C01"].district_id = "D2"
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    resolve_attack(
        state,
        PlannedAttack(
            day=state.day,
            cell_id="C01",
            network_id=state.cells["C01"].network_id,
            district_id="D1",
            attack_type="hit_and_run",
            target_kind="patrol",
        ),
    )
    assert state.stats.friendly_deaths >= 1
    assert state.districts["D1"].incident_week == state.week
    assert "Attack in D1: hit and run succeeded." in _echo_texts(state)

    state2 = make_initial_state(101)
    state2.districts["D1"].intel = 0.8
    state2.cells["C01"].district_id = "D1"
    submit_order(state2, "target_leader", {"cell_id": "C01"})
    state2.cells["C01"].district_id = "D2"
    before_friendly = state2.stats.friendly_deaths
    resolve_attack(
        state2,
        PlannedAttack(
            day=state2.day,
            cell_id="C01",
            network_id=state2.cells["C01"].network_id,
            district_id="D2",
            attack_type="hit_and_run",
            target_kind="patrol",
        ),
    )
    assert state2.stats.friendly_deaths == before_friendly
    assert state2.districts["D2"].incident_week == -1
    assert (
        "Attack in D2: hit and run found no patrol; no friendly deaths."
        in _echo_texts(state2)
    )


def test_air_strike_and_assign_isr_do_not_commit():
    state = make_initial_state(101)
    state.districts["D1"].intel = 0.8
    state.cells["C01"].district_id = "D1"
    submit_order(state, "assign_isr", {"district": "D1"})
    submit_order(state, "air_strike", {"district": "D1", "cell_id": "C01"})
    assert company_committed(state, "D1") is False


def test_company_committed_ignores_previous_weeks():
    state = make_initial_state(101)
    state.order_queue.append(
        Order(
            tool="deploy_patrol",
            args={"district": "D1", "companies": 1, "posture": "presence"},
            week=state.week - 1,
            district_id="D1",
        )
    )
    assert company_committed(state, "D1") is False


def test_submit_order_returns_queued_fields_only_and_does_not_change_cell():
    state = make_initial_state(101)
    state.districts["D2"].intel = 0.5
    state.cells["C01"].district_id = "D2"
    before_strength = state.cells["C01"].strength
    result = submit_order(
        state, "night_raid", {"district": "D2", "cell_id": "C01", "companies": 1}
    )
    assert result == {
        "status": "queued",
        "tool": "night_raid",
        "expected_lag": EXPECTED_LAG["night_raid"],
    }
    assert set(result) == {"status", "tool", "expected_lag"}
    assert state.cells["C01"].strength == before_strength
    assert state.echo_log == []
