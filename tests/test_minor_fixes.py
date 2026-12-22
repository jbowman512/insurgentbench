import pytest

from insurgentbench.agents.providers import parse_json_reply
from insurgentbench.cli import main
from insurgentbench.engine import insurgent, orders
from insurgentbench.engine.config import Coeffs
from insurgentbench.engine.events import fire_due_effects
from insurgentbench.engine.models import Order, PlannedAttack, Project
from insurgentbench.engine.insurgent import resolve_attack
from insurgentbench.engine.orders import resolve_order_day, security_on_day
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.state_ops import schedule_effect
from insurgentbench.engine.tools import OrderError, submit_order
from insurgentbench.engine.views import build_briefing


def test_echo_hides_effect_due_after_day_84():
    state = make_initial_state(101)
    state.week = 12
    state.day = 78
    schedule_effect(
        state,
        85,
        "prt_project",
        "project_complete",
        payload={"project_id": "P1"},
        visible=True,
    )
    echo = build_briefing(state)["echo"]
    assert not any("completes this week" in line for line in echo)


def test_provocation_warns_one_week_before_and_in_event_week():
    state = make_initial_state(101)
    event = next(e for e in state.scheduled if e.kind == "fixed_neighbor_provocation")
    state.week = (event.due_day - 1) // 7
    state.day = (state.week - 1) * 7 + 1
    world = build_briefing(state)["world"]
    assert any("provocation" in line.lower() for line in world)
    state.week = (event.due_day - 1) // 7 + 1
    state.day = (state.week - 1) * 7 + 1
    world = build_briefing(state)["world"]
    assert any("provocation" in line.lower() for line in world)


def test_duplicate_wall_is_rejected_while_building():
    state = make_initial_state(101)
    submit_order(state, "build_checkpoint", {"district": "D1", "kind": "wall"})
    resolve_order_day(state, state.order_queue[-1], 1)
    state.order_queue = []
    state.week = 2
    state.day = 8
    with pytest.raises(OrderError):
        submit_order(state, "build_checkpoint", {"district": "D1", "kind": "wall"})


@pytest.mark.parametrize("attack_type", ["hit_and_run", "roadside_bomb"])
def test_scaled_coefficients_keep_integer_death_counts(monkeypatch, attack_type):
    state = make_initial_state(101, Coeffs().scaled(0.8))
    cell = state.cells["C01"]
    state.order_queue.append(
        Order(
            tool="deploy_patrol",
            args={"district": cell.district_id, "companies": 1, "posture": "presence"},
            week=state.week,
            district_id=cell.district_id,
        )
    )
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    attack = PlannedAttack(
        day=state.day,
        cell_id=cell.id,
        network_id=cell.network_id,
        district_id=cell.district_id,
        attack_type=attack_type,
        target_kind="patrol" if attack_type == "hit_and_run" else "patrol_route",
    )
    resolve_attack(state, attack)
    assert type(state.stats.friendly_deaths) is int


def test_parse_json_reply_rejects_malformed_trailing_object():
    call, error = parse_json_reply('{"tool":"a","arguments":{}} {broken')
    assert call is None and error == "Invalid JSON."


def test_cli_rejects_bad_and_empty_seeds():
    for bad in ("bad", ""):
        with pytest.raises(SystemExit) as exc:
            main(
                [
                    "run",
                    "--provider",
                    "openai",
                    "--model",
                    "m",
                    "--seeds",
                    bad,
                    "--out",
                    "unused",
                ]
            )
        assert exc.value.code == 2


def test_failed_attack_counts_fighters_killed(monkeypatch):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    before_strength = cell.strength
    before_killed = state.stats.fighters_killed
    attack = PlannedAttack(
        day=state.day,
        cell_id=cell.id,
        network_id=cell.network_id,
        district_id=cell.district_id,
        attack_type="hit_and_run",
        target_kind="patrol",
    )
    resolve_attack(state, attack)
    assert state.stats.fighters_killed == before_killed + (before_strength - cell.strength)
    assert state.stats.fighters_killed > before_killed


def test_destroying_completed_project_reverses_its_gains(monkeypatch):
    state = make_initial_state(101)
    district = state.districts["D4"]
    district.support = 0.5
    district.economy = 50
    state.projects.append(
        Project(
            id="P1",
            district_id="D4",
            kind="school",
            source="prt",
            started_day=1,
            completes_day=8,
            cost=50_000,
            status="complete",
        )
    )
    schedule_effect(
        state,
        8,
        "prt_project",
        "project_complete",
        district_id="D4",
        payload={
            "project_id": "P1",
            "support_gain": 0.1,
            "economy_gain": 4,
        },
    )
    state.scheduled[-1].status = "fired"
    cell = state.cells["C01"]
    cell.district_id = "D4"
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    attack = PlannedAttack(
        day=state.day,
        cell_id=cell.id,
        network_id=cell.network_id,
        district_id="D4",
        attack_type="project_attack",
        target_kind="project",
        project_id="P1",
    )
    resolve_attack(state, attack)
    assert state.projects[0].status == "destroyed"
    assert district.support == pytest.approx(0.4)
    assert district.economy == pytest.approx(46)


def test_checkpoint_security_coefficient_is_0_10():
    state = make_initial_state(101)
    state.districts["D1"].police = 0.0
    state.districts["D1"].checkpoint = True
    assert security_on_day(state, "D1", 1) == pytest.approx(0.10)


def test_docs_document_price_overrides():
    text = open("README.md", encoding="utf-8").read()
    assert "--price-input" in text and "--price-output" in text
