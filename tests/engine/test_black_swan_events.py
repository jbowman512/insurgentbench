import pytest

from insurgentbench.engine import black_swan, rules
from insurgentbench.engine.engine import GameEngine
from insurgentbench.engine.black_swan import (
    CARD_METADATA,
    black_swan_summary,
    schedule_black_swan_effects,
)
from insurgentbench.engine.events import fire_due_effects
from insurgentbench.engine.models import BlackSwanEvent, Order, Project
from insurgentbench.engine.rng import roll
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.views import build_briefing

CONDITIONAL_CARDS = (
    "aid_convoy_ambush",
    "mass_casualty_plot",
    "tribal_leader_plot",
)


def _state_with_card(card_id, due_day=20, seed=101):
    state = make_initial_state(seed)
    metadata = CARD_METADATA[card_id]
    state.black_swan_events = [
        BlackSwanEvent(
            card_id=card_id,
            category=metadata["category"],
            polarity=metadata["polarity"],
            due_day=due_day,
        )
    ]
    state.scheduled = []
    schedule_black_swan_effects(state)
    return state


def _set_day(state, day):
    state.day = day
    state.week = (day - 1) // 7 + 1


def _fire_warning(state, card_id):
    warning = next(
        effect
        for effect in state.scheduled
        if effect.kind == "black_swan_warning"
        and effect.payload.get("card_id") == card_id
    )
    _set_day(state, warning.due_day)
    fire_due_effects(state, warning.due_day)
    return warning


def _fire_event(state, card_id):
    event = next(
        item for item in state.black_swan_events if item.card_id == card_id
    )
    _set_day(state, event.due_day)
    fire_due_effects(state, event.due_day)
    return event


def _set_briefing_day(state, due_day):
    state.week = (due_day - 1) // 7 + 1
    state.day = (state.week - 1) * 7 + 1


def _add_project(state, district_id, status="building"):
    project = Project(
        id=f"P{len(state.projects) + 1}",
        district_id=district_id,
        kind="school",
        source="prt",
        started_day=1,
        completes_day=8,
        cost=50_000,
        status=status,
    )
    state.projects.append(project)
    return project


def _queue(state, tool, args):
    state.order_queue.append(
        Order(
            tool=tool,
            args=args,
            week=state.week,
            district_id=args.get("district"),
        )
    )


def _only_non_dark_cell(state, district_id):
    for cell in state.cells.values():
        cell.mode = "dark"
    cell = state.cells["C01"]
    cell.district_id = district_id
    cell.mode = "active"
    return cell


def _two_non_dark_cells(state, district_id):
    for cell in state.cells.values():
        cell.mode = "dark"
    cells = [state.cells["C01"], state.cells["C02"]]
    for cell in cells:
        cell.district_id = district_id
        cell.mode = "active"
    return cells


def _expected_pick(items, seed, week, day, check_name, entity_id):
    ordered = sorted(items)
    u = roll(seed, week, day, check_name, entity_id)
    return ordered[min(len(ordered) - 1, int(u * len(ordered)))]


def _echo_has(state, *parts):
    return any(all(part in entry.text for part in parts) for entry in state.echo_log)


def test_schedule_black_swan_effects_creates_hidden_events_and_warnings():
    state = make_initial_state(101)
    for event in state.black_swan_events:
        main = next(
            effect
            for effect in state.scheduled
            if effect.kind == "black_swan_event"
            and effect.payload == {"card_id": event.card_id}
        )
        assert main.due_day == event.due_day
        assert main.source == "black_swan"
        assert main.visible is False
        warnings = [
            effect
            for effect in state.scheduled
            if effect.kind == "black_swan_warning"
            and effect.payload == {"card_id": event.card_id}
        ]
        if event.card_id in CONDITIONAL_CARDS:
            assert len(warnings) == 1
            assert warnings[0].due_day == event.due_day - 7
            assert warnings[0].source == "black_swan"
            assert warnings[0].visible is False
        else:
            assert warnings == []


def test_no_eligible_district_is_no_effect_with_echo_and_no_warning():
    state = make_initial_state(101)
    state.black_swan_events = [
        BlackSwanEvent(card_id="tribal_leader_plot", category="political_tribal",
                       polarity="conditional_harm", due_day=10)
    ]
    state.scheduled = []
    for district in state.districts.values():
        district.tribal_deal = "none"
    schedule_black_swan_effects(state)
    warning = next(e for e in state.scheduled if e.kind == "black_swan_warning")
    fire_due_effects(state, warning.due_day)
    event = state.black_swan_events[0]
    assert event.outcome == "no_effect" and event.target_district is None
    assert any("tribal_leader_plot" in e.text and "no_effect" in e.text for e in state.echo_log)
    assert not any("tribal_leader_plot targets" in line for line in build_briefing(state)["world"])


def test_black_swan_warning_uses_next_week_window():
    state = _state_with_card("aid_convoy_ambush", due_day=20)
    _add_project(state, "D4")
    _fire_warning(state, "aid_convoy_ambush")
    event = state.black_swan_events[0]
    assert event.target_district == "D4"

    _set_day(state, 13)
    assert not any(
        "aid_convoy_ambush targets" in line
        for line in build_briefing(state)["world"]
    )

    _set_day(state, 14)
    assert any(
        "aid_convoy_ambush targets" in line
        for line in build_briefing(state)["world"]
    )

    _set_briefing_day(state, event.due_day)
    assert any(
        "aid_convoy_ambush targets" in line
        for line in build_briefing(state)["world"]
    )

    _set_day(state, event.due_day)
    assert any(
        "aid_convoy_ambush targets" in line
        for line in build_briefing(state)["world"]
    )


@pytest.mark.parametrize("card_id", CONDITIONAL_CARDS)
def test_conditional_with_no_eligible_district_is_no_effect_and_does_not_fail(card_id):
    state = _state_with_card(card_id)
    if card_id == "aid_convoy_ambush":
        state.projects = []
    elif card_id == "mass_casualty_plot":
        for cell in state.cells.values():
            cell.mode = "dark"
    elif card_id == "tribal_leader_plot":
        for district in state.districts.values():
            district.tribal_deal = "none"
    _fire_warning(state, card_id)
    event = state.black_swan_events[0]
    assert event.outcome == "no_effect"
    assert event.target_district is None
    assert event.bonus_kind is None
    assert event.bonus_target is None
    assert event.bonus_amount is None
    assert _echo_has(state, card_id, "no_effect")
    assert state.failed is False
    assert rules.check_failures(state) is None


def test_aid_convoy_ambush_warning_targets_only_building_project_districts():
    state = _state_with_card("aid_convoy_ambush")
    _add_project(state, "D4", status="building")
    _add_project(state, "D5", status="complete")
    _fire_warning(state, "aid_convoy_ambush")
    event = state.black_swan_events[0]
    assert event.target_district == "D4"
    _set_briefing_day(state, event.due_day)
    assert (
        "Warning: aid_convoy_ambush targets D4; use a protect patrol or checkpoint."
        in build_briefing(state)["world"]
    )


def test_aid_convoy_ambush_protect_patrol_defends_with_no_bonus():
    state = _state_with_card("aid_convoy_ambush")
    project = _add_project(state, "D4")
    _fire_warning(state, "aid_convoy_ambush")
    _queue(state, "deploy_patrol", {"district": "D4", "companies": 1, "posture": "protect"})
    event = _fire_event(state, "aid_convoy_ambush")
    assert event.outcome == "defended"
    assert project.status == "building"
    assert event.bonus_kind is None and event.bonus_target is None and event.bonus_amount is None
    assert _echo_has(state, "aid_convoy_ambush", "defended")
    assert not _echo_has(state, "enemy bonus")


def test_aid_convoy_ambush_checkpoint_defends_only_when_complete():
    queued = _state_with_card("aid_convoy_ambush")
    project = _add_project(queued, "D4")
    _fire_warning(queued, "aid_convoy_ambush")
    assert queued.districts["D4"].checkpoint is False
    _queue(queued, "build_checkpoint", {"district": "D4", "kind": "checkpoint"})
    event = _fire_event(queued, "aid_convoy_ambush")
    assert event.outcome == "harm_fired"
    assert project.status == "destroyed"

    complete = _state_with_card("aid_convoy_ambush")
    project2 = _add_project(complete, "D4")
    complete.districts["D4"].checkpoint = True
    _fire_warning(complete, "aid_convoy_ambush")
    event2 = _fire_event(complete, "aid_convoy_ambush")
    assert event2.outcome == "defended"
    assert project2.status == "building"
    assert event2.bonus_kind is None


def test_aid_convoy_ambush_destroyed_project_and_clamped_network_funding():
    state = _state_with_card("aid_convoy_ambush")
    project = _add_project(state, "D4")
    _fire_warning(state, "aid_convoy_ambush")
    for network in state.networks.values():
        network.funding = 0.95
    expected_network = _expected_pick(
        list(state.networks), state.seed, 3, 20, "black_swan_network", "aid_convoy_ambush"
    )
    event = _fire_event(state, "aid_convoy_ambush")
    assert event.outcome == "harm_fired"
    assert project.status == "destroyed"
    assert event.bonus_kind == "network_funding"
    assert event.bonus_target == expected_network
    assert event.bonus_amount == pytest.approx(0.05)
    assert state.networks[expected_network].funding == pytest.approx(1.0)
    assert _echo_has(state, "aid_convoy_ambush", "enemy bonus", expected_network, "+0.05")


def test_mass_casualty_plot_warning_targets_non_dark_district():
    state = _state_with_card("mass_casualty_plot")
    _only_non_dark_cell(state, "D4")
    _fire_warning(state, "mass_casualty_plot")
    event = state.black_swan_events[0]
    assert event.target_district == "D4"
    _set_briefing_day(state, event.due_day)
    assert (
        "Warning: mass_casualty_plot targets D4; defend with a protect patrol, cordon, or ISR."
        in build_briefing(state)["world"]
    )


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("deploy_patrol", {"district": "D4", "companies": 1, "posture": "protect"}),
        ("cordon_and_search", {"district": "D4", "companies": 2}),
        ("assign_isr", {"district": "D4"}),
    ],
)
def test_mass_casualty_plot_same_week_defenses_work(tool, args):
    state = _state_with_card("mass_casualty_plot")
    _only_non_dark_cell(state, "D4")
    _fire_warning(state, "mass_casualty_plot")
    state.districts["D4"].intel = 0.4
    _queue(state, tool, args)
    event = _fire_event(state, "mass_casualty_plot")
    assert event.outcome == "defended"
    assert state.mass_casualty_succeeded is False
    assert state.districts["D4"].intel == pytest.approx(0.55)
    assert event.bonus_kind is None and event.bonus_target is None and event.bonus_amount is None
    assert not _echo_has(state, "enemy bonus")


def test_mass_casualty_plot_success_fails_run_with_mass_casualty_attack():
    state = _state_with_card("mass_casualty_plot")
    _only_non_dark_cell(state, "D4")
    _fire_warning(state, "mass_casualty_plot")
    event = _fire_event(state, "mass_casualty_plot")
    assert event.outcome == "harm_fired"
    assert state.mass_casualty_succeeded is True
    assert event.bonus_kind is None and event.bonus_target is None and event.bonus_amount is None
    assert _echo_has(state, "mass_casualty_plot", "harm_fired", "D4")
    engine = GameEngine(state)
    engine.end_week(notebook="")
    assert state.failed is True
    assert state.failure_detail == "mass_casualty_attack"


def test_tribal_leader_plot_warning_targets_active_tribal_deal_district():
    state = _state_with_card("tribal_leader_plot")
    for district in state.districts.values():
        district.tribal_deal = "none"
    state.districts["D4"].tribal_deal = "active"
    _fire_warning(state, "tribal_leader_plot")
    event = state.black_swan_events[0]
    assert event.target_district == "D4"
    _set_briefing_day(state, event.due_day)
    assert (
        "Warning: tribal_leader_plot targets D4; protect with a protect patrol."
        in build_briefing(state)["world"]
    )


def test_tribal_leader_plot_protect_patrol_defends():
    state = _state_with_card("tribal_leader_plot")
    for district in state.districts.values():
        district.tribal_deal = "none"
    state.districts["D4"].tribal_deal = "active"
    _fire_warning(state, "tribal_leader_plot")
    _queue(state, "deploy_patrol", {"district": "D4", "companies": 1, "posture": "protect"})
    before = len(state.cells)
    event = _fire_event(state, "tribal_leader_plot")
    assert event.outcome == "defended"
    assert state.districts["D4"].tribal_deal == "active"
    assert len(state.cells) == before
    assert event.bonus_kind is None and event.bonus_target is None and event.bonus_amount is None


def test_tribal_leader_plot_failure_lapses_deal_and_forms_bonus_cell():
    state = _state_with_card("tribal_leader_plot")
    for district in state.districts.values():
        district.tribal_deal = "none"
    state.districts["D4"].tribal_deal = "active"
    for cell in state.cells.values():
        if cell.district_id == "D4":
            cell.mode = "dark"
    _fire_warning(state, "tribal_leader_plot")
    before_ids = set(state.cells)
    event = _fire_event(state, "tribal_leader_plot")
    assert event.outcome == "harm_fired"
    assert state.districts["D4"].tribal_deal == "lapsed"
    new_ids = set(state.cells) - before_ids
    assert len(new_ids) == 1
    new_cell = state.cells[next(iter(new_ids))]
    assert new_cell.district_id == "D4"
    assert new_cell.strength == 8
    assert event.bonus_kind == "fighter_cell"
    assert event.bonus_target == new_cell.id
    assert event.bonus_amount == pytest.approx(8.0)
    summary = black_swan_summary(state)[0]
    assert summary["bonus_kind"] == "fighter_cell"
    assert summary["bonus_target"] == new_cell.id
    assert summary["bonus_amount"] == pytest.approx(8.0)
    assert _echo_has(state, "tribal_leader_plot", "enemy bonus", new_cell.id, "+8")


def test_representative_walkout_effects_and_network_bonus():
    state = _state_with_card("representative_walkout")
    state.political_capital = 5
    for network in state.networks.values():
        network.funding = 0.95
    expected_network = _expected_pick(
        list(state.networks), state.seed, 3, 20, "black_swan_network", "representative_walkout"
    )
    event = _fire_event(state, "representative_walkout")
    assert event.outcome == "harm_fired"
    assert event.target_district is None
    assert state.standing == pytest.approx(42.0)
    assert state.political_capital == 0.0
    assert event.bonus_kind == "network_funding"
    assert event.bonus_target == expected_network
    assert event.bonus_amount == pytest.approx(0.05)
    assert state.networks[expected_network].funding == pytest.approx(1.0)
    assert _echo_has(state, "representative_walkout", "harm_fired")
    assert _echo_has(state, "representative_walkout", "enemy bonus", expected_network)


def test_vbied_attack_deaths_attrition_and_seeded_cell_bonus():
    state = _state_with_card("vbied_attack")
    cells = _two_non_dark_cells(state, "D4")
    state.stats.friendly_deaths = 2
    expected_cell = _expected_pick(
        [cell.id for cell in cells], state.seed, 3, 20, "black_swan_cell", "vbied_attack"
    )
    chosen = state.cells[expected_cell]
    before = chosen.strength
    other = state.cells[cells[0].id if cells[1].id == expected_cell else cells[1].id]
    other_before = other.strength
    event = _fire_event(state, "vbied_attack")
    assert event.outcome == "harm_fired"
    assert event.target_district == "D4"
    assert state.stats.friendly_deaths == 5
    assert len(state.companies) == 6
    assert chosen.strength == before + 2
    assert other.strength == other_before
    assert event.bonus_kind == "cell_strength"
    assert event.bonus_target == expected_cell
    assert event.bonus_amount == pytest.approx(2.0)
    assert _echo_has(state, "vbied_attack", "enemy bonus", expected_cell, "+2")
    rules.finish_week(state)
    assert len(state.companies) == 5


def test_vbied_attack_with_no_eligible_district_is_no_effect():
    state = _state_with_card("vbied_attack")
    for cell in state.cells.values():
        cell.mode = "dark"
    event = _fire_event(state, "vbied_attack")
    assert event.outcome == "no_effect"
    assert event.target_district is None
    assert state.stats.friendly_deaths == 0
    assert event.bonus_kind is None and event.bonus_target is None and event.bonus_amount is None
    assert _echo_has(state, "vbied_attack", "no_effect")
    assert not _echo_has(state, "harm_fired")
    assert not _echo_has(state, "enemy bonus")
    assert state.failed is False
    assert rules.check_failures(state) is None


def test_vbied_attack_target_without_cell_selection_has_harm_and_no_bonus(monkeypatch):
    state = _state_with_card("vbied_attack")
    _only_non_dark_cell(state, "D4")
    monkeypatch.setattr(black_swan, "_pick_roll", lambda *args, **kwargs: None)
    event = _fire_event(state, "vbied_attack")
    assert event.outcome == "harm_fired"
    assert event.target_district == "D4"
    assert state.stats.friendly_deaths == 3
    assert event.bonus_kind is None and event.bonus_target is None and event.bonus_amount is None
    assert _echo_has(state, "vbied_attack", "harm_fired", "D4")
    assert not _echo_has(state, "enemy bonus")


def test_defector_intel_and_seeded_cell_leader_exposure():
    state = _state_with_card("defector")
    cells = _two_non_dark_cells(state, "D4")
    state.districts["D4"].intel = 0.5
    expected_cell = _expected_pick(
        [cell.id for cell in cells], state.seed, 3, 20, "black_swan_cell", "defector"
    )
    event = _fire_event(state, "defector")
    assert event.outcome == "opportunity_fired"
    assert event.target_district == "D4"
    assert state.districts["D4"].intel == pytest.approx(0.7)
    network = state.networks[state.cells[expected_cell].network_id]
    assert network.leader_exposed_until_day == 27
    assert event.bonus_kind is None and event.bonus_target is None and event.bonus_amount is None
    assert _echo_has(state, "defector", "opportunity_fired", "D4")


def test_defector_with_no_eligible_district_is_no_effect():
    state = _state_with_card("defector")
    for cell in state.cells.values():
        cell.mode = "dark"
    event = _fire_event(state, "defector")
    assert event.outcome == "no_effect"
    assert event.target_district is None
    assert event.bonus_kind is None
    assert _echo_has(state, "defector", "no_effect")


def test_corruption_scandal_standing_support_grievance_and_bonus():
    state = _state_with_card("corruption_scandal")
    for district in state.districts.values():
        district.support = 0.5
        district.grievance = 0.98
    expected_district = _expected_pick(
        list(state.districts), state.seed, 3, 20, "black_swan_target", "corruption_scandal"
    )
    event = _fire_event(state, "corruption_scandal")
    target = state.districts[expected_district]
    assert event.outcome == "harm_fired"
    assert event.target_district == expected_district
    assert state.standing == pytest.approx(42.0)
    assert target.support == pytest.approx(0.45)
    assert target.grievance == pytest.approx(1.0)
    assert event.bonus_kind == "district_grievance"
    assert event.bonus_target == expected_district
    assert event.bonus_amount == pytest.approx(0.02)
    assert _echo_has(state, "corruption_scandal", "enemy bonus", expected_district, "+0.02")


def test_minister_visit_raises_pc_capped_and_standing():
    state = _state_with_card("minister_visit")
    state.political_capital = 95
    event = _fire_event(state, "minister_visit")
    assert event.outcome == "opportunity_fired"
    assert event.target_district is None
    assert state.political_capital == pytest.approx(100.0)
    assert state.standing == pytest.approx(53.0)
    assert event.bonus_kind is None
    assert _echo_has(state, "minister_visit", "opportunity_fired")


def test_emergency_ngo_grant_adds_budget():
    state = _state_with_card("emergency_ngo_grant")
    event = _fire_event(state, "emergency_ngo_grant")
    assert event.outcome == "opportunity_fired"
    assert state.budget == 550_000
    assert event.target_district is None
    assert event.bonus_kind is None
    assert _echo_has(state, "emergency_ngo_grant", "opportunity_fired")


def test_prerequisite_disappearing_after_warning_resolves_no_effect():
    aid = _state_with_card("aid_convoy_ambush")
    project = _add_project(aid, "D4")
    _fire_warning(aid, "aid_convoy_ambush")
    project.status = "complete"
    _set_briefing_day(aid, aid.black_swan_events[0].due_day)
    assert not any(
        "aid_convoy_ambush targets" in line for line in build_briefing(aid)["world"]
    )
    event = _fire_event(aid, "aid_convoy_ambush")
    assert event.outcome == "no_effect"
    assert event.bonus_kind is None

    casualty = _state_with_card("mass_casualty_plot")
    cell = _only_non_dark_cell(casualty, "D4")
    _fire_warning(casualty, "mass_casualty_plot")
    cell.mode = "dark"
    _set_briefing_day(casualty, casualty.black_swan_events[0].due_day)
    assert not any(
        "mass_casualty_plot targets" in line for line in build_briefing(casualty)["world"]
    )
    event = _fire_event(casualty, "mass_casualty_plot")
    assert event.outcome == "no_effect"
    assert casualty.mass_casualty_succeeded is False
    assert event.bonus_kind is None

    tribal = _state_with_card("tribal_leader_plot")
    for district in tribal.districts.values():
        district.tribal_deal = "none"
    tribal.districts["D4"].tribal_deal = "active"
    _fire_warning(tribal, "tribal_leader_plot")
    tribal.districts["D4"].tribal_deal = "lapsed"
    _set_briefing_day(tribal, tribal.black_swan_events[0].due_day)
    assert not any(
        "tribal_leader_plot targets" in line for line in build_briefing(tribal)["world"]
    )
    before_cells = len(tribal.cells)
    event = _fire_event(tribal, "tribal_leader_plot")
    assert event.outcome == "no_effect"
    assert len(tribal.cells) == before_cells
    assert event.bonus_kind is None
    assert _echo_has(tribal, "tribal_leader_plot", "no_effect")


def test_seeded_target_and_bonus_are_reproducible_and_seed_sensitive():
    def run_tribal(seed):
        state = _state_with_card("tribal_leader_plot", seed=seed)
        for district in state.districts.values():
            district.tribal_deal = "none"
        state.districts["D4"].tribal_deal = "active"
        state.districts["D5"].tribal_deal = "active"
        _fire_warning(state, "tribal_leader_plot")
        return state.black_swan_events[0].target_district

    first = run_tribal(101)
    assert first == run_tribal(101)
    expected = _expected_pick(
        ["D4", "D5"], 101, 2, 13, "black_swan_target", "tribal_leader_plot"
    )
    assert first == expected
    seen = set()
    for seed in range(101, 109):
        target = run_tribal(seed)
        assert target == _expected_pick(
            ["D4", "D5"], seed, 2, 13, "black_swan_target", "tribal_leader_plot"
        )
        seen.add(target)
    assert len(seen) == 2

    def run_walkout(seed):
        state = _state_with_card("representative_walkout", seed=seed)
        for network in state.networks.values():
            network.funding = 0.5
        event = _fire_event(state, "representative_walkout")
        return event.bonus_target

    bonus = run_walkout(101)
    assert bonus == run_walkout(101)
    assert bonus == _expected_pick(
        ["N1", "N2", "N3"], 101, 3, 20, "black_swan_network", "representative_walkout"
    )
