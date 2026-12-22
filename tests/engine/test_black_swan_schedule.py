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
