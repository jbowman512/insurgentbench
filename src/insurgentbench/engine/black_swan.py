from itertools import permutations

from .config import DAYS_PER_WEEK
from .models import BlackSwanEvent, GameState
from .rng import roll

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
