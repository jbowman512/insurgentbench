from itertools import permutations

from .config import DAYS_PER_WEEK
from .models import BlackSwanEvent, GameState, ScheduledEffect
from .rng import roll
from .state_ops import (
    add_echo,
    add_fighters,
    add_friendly_deaths,
    change_standing,
    non_dark_cells,
    schedule_effect,
)

CATEGORIES = ("funding_logistics", "security", "political_tribal")
POLARITIES = ("unavoidable_harm", "conditional_harm", "opportunity")
BANDS = (
    ("band_1", 2, 4),
    ("band_2", 5, 7),
    ("band_3", 8, 10),
)

CARD_BY_PAIR = {
    ("funding_logistics", "unavoidable_harm"): "representative_walkout",
    ("funding_logistics", "conditional_harm"): "aid_convoy_ambush",
    ("funding_logistics", "opportunity"): "emergency_ngo_grant",
    ("security", "unavoidable_harm"): "vbied_attack",
    ("security", "conditional_harm"): "mass_casualty_plot",
    ("security", "opportunity"): "defector",
    ("political_tribal", "unavoidable_harm"): "corruption_scandal",
    ("political_tribal", "conditional_harm"): "tribal_leader_plot",
    ("political_tribal", "opportunity"): "minister_visit",
}

_CARD_DETAILS = {
    "representative_walkout": {
        "target_timing": "none",
        "eligible": "none",
        "warning_required": False,
    },
    "aid_convoy_ambush": {
        "target_timing": "warning",
        "eligible": "active_project",
        "warning_required": True,
    },
    "emergency_ngo_grant": {
        "target_timing": "none",
        "eligible": "none",
        "warning_required": False,
    },
    "vbied_attack": {
        "target_timing": "fire",
        "eligible": "non_dark_cell",
        "warning_required": False,
    },
    "mass_casualty_plot": {
        "target_timing": "warning",
        "eligible": "non_dark_cell",
        "warning_required": True,
    },
    "defector": {
        "target_timing": "fire",
        "eligible": "non_dark_cell",
        "warning_required": False,
    },
    "corruption_scandal": {
        "target_timing": "fire",
        "eligible": "any_district",
        "warning_required": False,
    },
    "tribal_leader_plot": {
        "target_timing": "warning",
        "eligible": "active_tribal_deal",
        "warning_required": True,
    },
    "minister_visit": {
        "target_timing": "none",
        "eligible": "none",
        "warning_required": False,
    },
}

CARD_METADATA = {
    card_id: {
        "card_id": card_id,
        "category": category,
        "polarity": polarity,
        **_CARD_DETAILS[card_id],
    }
    for (category, polarity), card_id in CARD_BY_PAIR.items()
}


def _pick(options, value: float):
    return options[min(len(options) - 1, int(value * len(options)))]


def select_black_swan_events(state: GameState) -> list[BlackSwanEvent]:
    matching = _pick(
        tuple(permutations(POLARITIES)),
        roll(state.seed, 0, 0, "black_swan_matching", "campaign"),
    )
    polarity_by_category = dict(zip(CATEGORIES, matching))

    band_order = _pick(
        tuple(permutations(range(len(CATEGORIES)))),
        roll(state.seed, 0, 0, "black_swan_band_order", "campaign"),
    )
    fixed_days = {
        effect.due_day
        for effect in state.scheduled
        if effect.source == "fixed_event"
    }

    events = []
    for band_index, (band_id, start_week, end_week) in enumerate(BANDS):
        category = CATEGORIES[band_order[band_index]]
        polarity = polarity_by_category[category]
        low = (start_week - 1) * DAYS_PER_WEEK + 1
        high = end_week * DAYS_PER_WEEK
        pick = roll(state.seed, 0, 0, "black_swan_due_day", band_id)
        due_day = low + min(high - low, int(pick * (high - low + 1)))
        while due_day in fixed_days:
            if due_day < high:
                due_day += 1
            else:
                due_day = next(
                    day for day in range(low, high + 1) if day not in fixed_days
                )
                break
        events.append(
            BlackSwanEvent(
                card_id=CARD_BY_PAIR[(category, polarity)],
                category=category,
                polarity=polarity,
                due_day=due_day,
            )
        )
    state.black_swan_events = events
    return events


CONDITIONAL_CARD_IDS = frozenset(
    {
        "aid_convoy_ambush",
        "mass_casualty_plot",
        "tribal_leader_plot",
    }
)


def schedule_black_swan_effects(state: GameState) -> None:
    for event in state.black_swan_events:
        schedule_effect(
            state,
            event.due_day,
            "black_swan",
            "black_swan_event",
            payload={"card_id": event.card_id},
            visible=False,
        )
        if event.card_id in CONDITIONAL_CARD_IDS:
            schedule_effect(
                state,
                event.due_day - 7,
                "black_swan",
                "black_swan_warning",
                payload={"card_id": event.card_id},
                visible=False,
            )


def _find_event(state: GameState, card_id: str | None) -> BlackSwanEvent | None:
    if card_id is None:
        return None
    return next(
        (event for event in state.black_swan_events if event.card_id == card_id),
        None,
    )


def _active_building_projects(state: GameState, district_id: str) -> list:
    return sorted(
        (
            project
            for project in state.projects
            if project.district_id == district_id and project.status == "building"
        ),
        key=lambda project: project.id,
    )


def _eligible_districts(state: GameState, card_id: str) -> list[str]:
    if card_id == "aid_convoy_ambush":
        return sorted(
            {
                project.district_id
                for project in state.projects
                if project.status == "building"
                and project.district_id in state.districts
            }
        )
    if card_id in ("vbied_attack", "mass_casualty_plot", "defector"):
        return sorted(
            district.id
            for district in state.districts.values()
            if non_dark_cells(state, district.id)
        )
    if card_id == "corruption_scandal":
        return sorted(state.districts)
    if card_id == "tribal_leader_plot":
        return sorted(
            district.id
            for district in state.districts.values()
            if district.tribal_deal == "active"
        )
    return []


def _select_target(state: GameState, card_id: str) -> str | None:
    options = _eligible_districts(state, card_id)
    if not options:
        return None
    value = roll(state.seed, state.week, state.day, "black_swan_target", card_id)
    return options[min(len(options) - 1, int(value * len(options)))]


def _pick_roll(state: GameState, options: list, check_name: str, card_id: str):
    if not options:
        return None
    value = roll(state.seed, state.week, state.day, check_name, card_id)
    return options[min(len(options) - 1, int(value * len(options)))]


def prerequisite_valid(
    state: GameState, card_id: str, district_id: str | None
) -> bool:
    if district_id is None or district_id not in state.districts:
        return False
    district = state.districts[district_id]
    if card_id == "aid_convoy_ambush":
        return bool(_active_building_projects(state, district_id))
    if card_id == "mass_casualty_plot":
        return bool(non_dark_cells(state, district_id))
    if card_id == "tribal_leader_plot":
        return district.tribal_deal == "active"
    return True


def _order_district(order) -> str | None:
    return order.args.get("district") or order.district_id


def _has_protect_patrol(state: GameState, district_id: str) -> bool:
    return any(
        order.tool == "deploy_patrol"
        and _order_district(order) == district_id
        and order.args.get("posture") == "protect"
        and order.args.get("companies", 0) >= 1
        for order in state.order_queue
    )


def _has_active_cordon(state: GameState, district_id: str) -> bool:
    return any(
        order.tool == "cordon_and_search"
        and _order_district(order) == district_id
        for order in state.order_queue
    )


def _has_active_isr(state: GameState, district_id: str) -> bool:
    district = state.districts[district_id]
    if district.isr_until_day >= state.day:
        return True
    return any(
        order.tool == "assign_isr" and _order_district(order) == district_id
        for order in state.order_queue
    )


def _has_checkpoint(state: GameState, district_id: str) -> bool:
    return state.districts[district_id].checkpoint is True


def _finish_event(state: GameState, event: BlackSwanEvent, outcome: str) -> None:
    event.outcome = outcome
    target = event.target_district
    suffix = f" in {target}." if target else "."
    add_echo(state, f"Black swan {event.card_id}: {outcome}{suffix}")


def _set_bonus(
    state: GameState,
    event: BlackSwanEvent,
    kind: str,
    target: str,
    amount: float,
) -> None:
    event.bonus_kind = kind
    event.bonus_target = target
    event.bonus_amount = amount
    add_echo(
        state,
        f"Black swan {event.card_id}: enemy bonus {kind} on {target} {amount:+g}.",
    )


def _network_funding_bonus(state: GameState, event: BlackSwanEvent) -> None:
    network_id = _pick_roll(
        state, sorted(state.networks), "black_swan_network", event.card_id
    )
    if network_id is None:
        return
    network = state.networks[network_id]
    before = network.funding
    after = min(1.0, max(0.0, before + 0.10))
    network.funding = after
    _set_bonus(state, event, "network_funding", network_id, after - before)


def _resolve_conditional(state: GameState, event: BlackSwanEvent) -> None:
    target = event.target_district
    if target is None or not prerequisite_valid(state, event.card_id, target):
        _finish_event(state, event, "no_effect")
        return
    if event.card_id == "aid_convoy_ambush":
        if _has_protect_patrol(state, target) or _has_checkpoint(state, target):
            _finish_event(state, event, "defended")
            return
        for project in _active_building_projects(state, target):
            project.status = "destroyed"
        _finish_event(state, event, "harm_fired")
        _network_funding_bonus(state, event)
        return
    if event.card_id == "mass_casualty_plot":
        if (
            _has_protect_patrol(state, target)
            or _has_active_cordon(state, target)
            or _has_active_isr(state, target)
        ):
            district = state.districts[target]
            district.intel = min(1.0, district.intel + 0.15)
            _finish_event(state, event, "defended")
            return
        state.mass_casualty_succeeded = True
        _finish_event(state, event, "harm_fired")
        return
    if event.card_id == "tribal_leader_plot":
        if _has_protect_patrol(state, target):
            _finish_event(state, event, "defended")
            return
        district = state.districts[target]
        district.tribal_deal = "lapsed"
        district.tribal_deal_next_payment_day = 0
        _finish_event(state, event, "harm_fired")
        cell = add_fighters(state, target, 8)
        _set_bonus(state, event, "fighter_cell", cell.id, 8.0)
        return


def _resolve_event(state: GameState, event: BlackSwanEvent) -> None:
    card_id = event.card_id
    if card_id == "representative_walkout":
        change_standing(state, -8.0)
        state.political_capital = max(0.0, state.political_capital - 10.0)
        _finish_event(state, event, "harm_fired")
        _network_funding_bonus(state, event)
        return
    if card_id == "emergency_ngo_grant":
        state.budget += 50_000
        _finish_event(state, event, "opportunity_fired")
        return
    if card_id == "vbied_attack":
        target = _select_target(state, card_id)
        event.target_district = target
        if target is None:
            _finish_event(state, event, "no_effect")
            return
        add_friendly_deaths(state, 3)
        _finish_event(state, event, "harm_fired")
        cells = non_dark_cells(state, target)
        cell = _pick_roll(state, cells, "black_swan_cell", card_id)
        if cell is not None:
            cell.strength += 2
            _set_bonus(state, event, "cell_strength", cell.id, 2.0)
        return
    if card_id == "defector":
        target = _select_target(state, card_id)
        event.target_district = target
        if target is None:
            _finish_event(state, event, "no_effect")
            return
        district = state.districts[target]
        district.intel = min(1.0, district.intel + 0.20)
        cells = non_dark_cells(state, target)
        cell = _pick_roll(state, cells, "black_swan_cell", card_id)
        if cell is not None:
            network = state.networks[cell.network_id]
            network.leader_exposed_until_day = max(
                network.leader_exposed_until_day, state.day + 7
            )
        _finish_event(state, event, "opportunity_fired")
        return
    if card_id == "corruption_scandal":
        target = _select_target(state, card_id)
        event.target_district = target
        if target is None:
            _finish_event(state, event, "no_effect")
            return
        district = state.districts[target]
        change_standing(state, -8.0)
        district.support = max(0.0, min(1.0, district.support - 0.05))
        _finish_event(state, event, "harm_fired")
        before = district.grievance
        after = min(1.0, max(0.0, before + 0.05))
        district.grievance = after
        _set_bonus(state, event, "district_grievance", target, after - before)
        return
    if card_id == "minister_visit":
        state.political_capital = min(100.0, state.political_capital + 8.0)
        change_standing(state, 3.0)
        _finish_event(state, event, "opportunity_fired")
        return


def _warning_handler(state: GameState, effect: ScheduledEffect) -> None:
    card_id = effect.payload.get("card_id")
    event = _find_event(state, card_id)
    if event is None or event.outcome is not None:
        return
    if card_id not in CONDITIONAL_CARD_IDS:
        return
    target = _select_target(state, card_id)
    if target is None:
        event.bonus_kind = None
        event.bonus_target = None
        event.bonus_amount = None
        _finish_event(state, event, "no_effect")
        return
    event.target_district = target


def _event_handler(state: GameState, effect: ScheduledEffect) -> None:
    card_id = effect.payload.get("card_id")
    event = _find_event(state, card_id)
    if event is None or event.outcome is not None:
        return
    event.bonus_kind = None
    event.bonus_target = None
    event.bonus_amount = None
    if card_id in CONDITIONAL_CARD_IDS:
        _resolve_conditional(state, event)
    else:
        _resolve_event(state, event)


def black_swan_summary(state: GameState) -> list[dict]:
    entries = [
        {
            "card_id": event.card_id,
            "category": event.category,
            "polarity": event.polarity,
            "due_day": event.due_day,
            "target_district": event.target_district,
            "outcome": event.outcome or "unfired",
            "bonus_kind": event.bonus_kind,
            "bonus_target": event.bonus_target,
            "bonus_amount": event.bonus_amount,
        }
        for event in state.black_swan_events
    ]
    return sorted(entries, key=lambda entry: entry["due_day"])
