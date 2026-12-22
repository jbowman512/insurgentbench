from insurgentbench.agents import cost
from insurgentbench.watcher.totals import TotalsTracker


def test_totals_tracks_usage_and_tool_results():
    tracker = TotalsTracker(
        "m", {"input": 1.0, "output": 2.0, "cache_read": 0.5}
    )
    totals = tracker.update(
        {"type": "message", "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 2}}
    )
    assert totals == {
        "input_tokens": 10,
        "output_tokens": 5,
        "cache_read_tokens": 2,
        "cost_usd": 21 / 1_000_000,
        "cost_known": True,
        "tool_calls": 0,
    }
    assert tracker.update({"type": "tool_result", "result": {"ok": True}}) is None
    totals = tracker.update(
        {"type": "message", "usage": {"input_tokens": 4, "output_tokens": 1, "cache_read_tokens": 0}}
    )
    assert totals["input_tokens"] == 14
    assert totals["output_tokens"] == 6
    assert totals["tool_calls"] == 1
    assert totals["cost_usd"] == (14 * 1.0 + 6 * 2.0 + 2 * 0.5) / 1_000_000


def test_totals_cost_unknown_without_prices(monkeypatch):
    monkeypatch.setattr(cost, "PRICES", {})
    tracker = TotalsTracker("model-with-no-price", None)
    totals = tracker.update(
        {"type": "message", "usage": {"input_tokens": 7, "output_tokens": 3, "cache_read_tokens": 0}}
    )
    assert totals["cost_known"] is False
    assert totals["cost_usd"] is None
    assert totals["input_tokens"] == 7
    assert tracker.snapshot()["tool_calls"] == 0


def test_totals_missing_or_non_dict_usage_preserves_prior_totals():
    tracker = TotalsTracker("m", {"input": 1.0, "output": 2.0, "cache_read": 0.5})
    for entry in (
        {"type": "message"},
        {"type": "message", "usage": None},
        {"type": "message", "usage": "bad"},
    ):
        totals = tracker.update(entry)
        assert totals is not None
        assert totals["input_tokens"] == 0
        assert totals["output_tokens"] == 0
        assert totals["cache_read_tokens"] == 0
        assert totals["tool_calls"] == 0
        assert totals["cost_usd"] == 0

    prior = tracker.update(
        {
            "type": "message",
            "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 2},
        }
    )
    for entry in (
        {"type": "message"},
        {"type": "message", "usage": None},
        {"type": "message", "usage": "bad"},
    ):
        totals = tracker.update(entry)
        assert totals == prior
