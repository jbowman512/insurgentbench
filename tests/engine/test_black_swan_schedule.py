from itertools import permutations

from insurgentbench.engine.black_swan import (
    BANDS,
    POLARITIES,
    black_swan_summary,
)
from insurgentbench.engine.config import OFFICIAL_SEEDS
from insurgentbench.engine.scenarios import make_initial_state


def _events_in_band(events, start_week, end_week):
    low = (start_week - 1) * 7 + 1
    high = end_week * 7
    return [event for event in events if low <= event.due_day <= high]


def _band_category_order(events):
    order = []
    for _band_id, start_week, end_week in BANDS:
        in_band = _events_in_band(events, start_week, end_week)
        assert len(in_band) == 1
        order.append(in_band[0].category)
    return tuple(order)


def test_official_seed_schedule_has_one_card_per_polarity_and_band():
    for seed in OFFICIAL_SEEDS:
        state = make_initial_state(seed)
        events = state.black_swan_events
        assert len(events) == 3
        assert len({event.category for event in events}) == 3
        assert {event.polarity for event in events} == set(POLARITIES)
        fixed_days = {
            event.due_day
            for event in state.scheduled
            if event.source == "fixed_event"
        }
        assert all(event.due_day not in fixed_days for event in events)
        for _band_id, start_week, end_week in BANDS:
            in_band = _events_in_band(events, start_week, end_week)
            assert len(in_band) == 1


def test_schedule_is_seeded_and_all_six_matchings_are_selectable(monkeypatch):
    from insurgentbench.engine import black_swan

    state = make_initial_state(101)
    assert black_swan_summary(state) == black_swan_summary(make_initial_state(101))
    assert all(item["outcome"] == "unfired" for item in black_swan_summary(state))
    seen = set()
    for index in range(6):
        def fake_roll(seed, week, day, check, entity, _i=index):
            if check == "black_swan_matching":
                return (_i + 0.5) / 6.0
            return 0.5

        monkeypatch.setattr(black_swan, "roll", fake_roll)
        fresh = make_initial_state(101)
        matching = tuple(
            event.polarity
            for category in black_swan.CATEGORIES
            for event in fresh.black_swan_events
            if event.category == category
        )
        seen.add(matching)
    assert len(seen) == 6


def test_all_six_band_orders_are_selectable(monkeypatch):
    from insurgentbench.engine import black_swan

    seen = set()
    for index in range(6):
        def fake_roll(seed, week, day, check, entity, _index=index):
            if check == "black_swan_band_order":
                return (_index + 0.5) / 6.0
            return 0.5

        monkeypatch.setattr(black_swan, "roll", fake_roll)
        fresh = make_initial_state(101)
        seen.add(_band_category_order(fresh.black_swan_events))
    assert seen == set(permutations(black_swan.CATEGORIES))


def test_drawn_fixed_event_day_advances_to_next_day_in_band(monkeypatch):
    from insurgentbench.engine import black_swan

    band_id, start_week, end_week = BANDS[1]
    low = (start_week - 1) * 7 + 1
    high = end_week * 7
    baseline = make_initial_state(101)
    fixed_days = {
        effect.due_day
        for effect in baseline.scheduled
        if effect.source == "fixed_event"
    }
    fixed_day = next(
        day
        for day in sorted(fixed_days)
        if low < day < high and day + 1 not in fixed_days
    )
    pick = (fixed_day - low + 0.5) / (high - low + 1)

    def fake_roll(seed, week, day, check, entity):
        if check == "black_swan_matching":
            return 0.0
        if check == "black_swan_band_order":
            return 0.0
        if check == "black_swan_due_day" and entity == band_id:
            return pick
        return 0.5

    monkeypatch.setattr(black_swan, "roll", fake_roll)
    state = make_initial_state(101)
    fixed_days = {
        effect.due_day
        for effect in state.scheduled
        if effect.source == "fixed_event"
    }
    assert fixed_day in fixed_days
    in_band = _events_in_band(state.black_swan_events, start_week, end_week)
    assert len(in_band) == 1
    assert in_band[0].due_day == fixed_day + 1
    assert in_band[0].due_day not in fixed_days
    assert low <= in_band[0].due_day <= high
