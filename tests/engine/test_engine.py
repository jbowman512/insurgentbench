import pytest

from insurgentbench.engine.engine import GameEngine, ToolCallLimitError
from insurgentbench.engine.scoring import state_hash
from insurgentbench.engine.state_ops import schedule_effect


def test_start_state_and_briefing():
    e = GameEngine.start(101)
    assert (e.week, e.day, e.finished) == (1, 1, False)
    b = e.briefing()
    assert b["week"] == 1 and len(b["districts"]) == 9


def test_no_order_campaign_finishes_after_twelve_weeks():
    e = GameEngine.start(101)
    for _ in range(12):
        e.end_week(notebook="No orders.")
    assert e.finished and e.state.day == 84
    summary = e.final_summary()
    assert summary["status"] == "failed"
    assert summary["status_detail"] == "kpi_floor"
    assert summary["insurgents_remaining"] > 200
    with pytest.raises(RuntimeError):
        e.end_week()
    assert len(e.state.history) == 12 and len(e.state.snapshots) == 3


def test_tool_call_limit_is_thirty():
    s = GameEngine.start(101)
    assert s.max_tool_calls_per_week == 30
    s.state.week_usage["tool_points_used"] = 26
    with pytest.raises(ToolCallLimitError):
        s.apply_order("air_strike", {"district": "D1", "cell_id": "C01"})
    assert s.state.week_usage["tool_points_used"] == 26


def test_invalid_order_returns_error_and_does_not_change_hash_except_spent_point():
    e = GameEngine.start(101)
    before = e.state_hash()
    budget = e.state.budget
    political_capital = e.state.political_capital
    companies = [c.busy_until_day for c in e.state.companies]
    result = e.apply_order("deploy_patrol", {"district": "NOPE", "companies": 1, "posture": "presence"})
    assert result["ok"] is False
    assert e.state.order_queue == []
    assert e.state.budget == budget
    assert e.state.political_capital == political_capital
    assert [c.busy_until_day for c in e.state.companies] == companies
    assert e.state.week_usage["tool_points_used"] == 1
    assert e.state_hash() != before


def test_invalid_calls_count_toward_limit():
    e = GameEngine.start(101)
    for _ in range(30):
        result = e.apply_order("deploy_patrol", {"district": "NOPE", "companies": 1, "posture": "presence"})
        assert result["ok"] is False
    with pytest.raises(ToolCallLimitError):
        e.apply_order("brief_legislature", {"focus": "progress"})


def test_same_seed_and_orders_are_deterministic():
    def run(seed):
        e = GameEngine.start(seed)
        for _ in range(12):
            e.apply_order("deploy_patrol", {"district": "D1", "companies": 1, "posture": "presence"})
            e.end_week(notebook="Same plan.")
        return e.state_hash(), e.final_summary()

    h1, s1 = run(101)
    h2, s2 = run(101)
    assert h1 == h2 and s1 == s2
    assert h1 != run(102)[0]


def test_effect_due_day_85_never_fires_and_fixed_events_fire():
    e = GameEngine.start(101)
    schedule_effect(
        e.state,
        85,
        "test",
        "build_complete",
        payload={"district_id": "D1", "kind": "checkpoint"},
    )
    for _ in range(12):
        e.end_week()
    late = [x for x in e.state.scheduled if x.kind == "build_complete"][-1]
    assert late.status == "pending"
    assert e.state.districts["D1"].checkpoint is False
    for kind, due in (("fixed_donor_conference", 42), ("fixed_budget_review", 56)):
        event = next(x for x in e.state.scheduled if x.kind == kind)
        assert event.due_day == due and event.status == "fired"
