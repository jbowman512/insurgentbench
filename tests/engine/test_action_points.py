import pytest

from insurgentbench.engine.engine import GameEngine, ToolCallLimitError


def test_action_points_spend_weights_and_reset_without_carryover():
    engine = GameEngine.start(101, max_tool_calls_per_week=10)
    engine.apply_order("assign_isr", {"district": "D1"})
    engine.apply_order("deploy_patrol", {"district": "D1", "companies": 1, "posture": "presence"})
    assert engine.state.week_usage["tool_points_used"] == 2
    assert engine.state.tool_points_total == 2
    engine.end_week()
    assert engine.state.week_usage["tool_points_used"] == 0
    assert engine.state.tool_points_total == 2


def test_over_limit_known_tool_spends_zero_even_with_bad_args():
    engine = GameEngine.start(101, max_tool_calls_per_week=2)
    before = engine.state.budget, engine.state.political_capital
    with pytest.raises(ToolCallLimitError, match="tool_call_limit"):
        engine.apply_order("air_strike", {"bad": "args"})
    assert engine.state.week_usage["tool_points_used"] == 0
    assert (engine.state.budget, engine.state.political_capital) == before
    assert engine.state.order_queue == []


def test_invalid_call_spends_one_and_unknown_at_zero_limits():
    engine = GameEngine.start(101, max_tool_calls_per_week=2)
    result = engine.apply_order("deploy_patrol", {"district": "NOPE", "companies": 1, "posture": "presence"})
    assert result["ok"] is False
    assert engine.state.week_usage["tool_points_used"] == 1
    assert engine.state.order_queue == []
    engine.end_week()
    result = engine.apply_order("no_such_tool", {})
    assert result["ok"] is False
    assert engine.state.week_usage["tool_points_used"] == 1
    result = engine.apply_order("no_such_tool", {})
    assert result["ok"] is False
    assert engine.state.week_usage["tool_points_used"] == 2
    with pytest.raises(ToolCallLimitError):
        engine.apply_order("no_such_tool", {})


def test_weighted_success_spends_tool_point_cost():
    engine = GameEngine.start(101)
    result = engine.apply_order("brief_legislature", {"focus": "progress"})
    assert result["ok"] is True
    assert engine.state.week_usage["tool_points_used"] == 3
    assert engine.state.tool_points_total == 3


def test_known_weighted_tool_invalid_args_spends_one():
    engine = GameEngine.start(101, max_tool_calls_per_week=10)
    result = engine.apply_order("brief_legislature", {"focus": "not_a_focus"})
    assert result["ok"] is False
    assert engine.state.week_usage["tool_points_used"] == 1


def test_remaining_points_cover_known_tool_cost():
    engine = GameEngine.start(101, max_tool_calls_per_week=5)
    engine.state.week_usage["tool_points_used"] = 1
    with pytest.raises(ToolCallLimitError, match="tool_call_limit"):
        engine.apply_order("air_strike", {"bad": "args"})
    assert engine.state.week_usage["tool_points_used"] == 1


def test_thirty_invalid_calls_consume_pool():
    engine = GameEngine.start(101)
    for _ in range(30):
        result = engine.apply_order("deploy_patrol", {"district": "NOPE", "companies": 1, "posture": "presence"})
        assert result["ok"] is False
    assert engine.state.week_usage["tool_points_used"] == 30
    assert engine.state.tool_points_total == 30
    with pytest.raises(ToolCallLimitError, match="tool_call_limit"):
        engine.apply_order("deploy_patrol", {"district": "D1", "companies": 1, "posture": "presence"})


def test_tool_points_used_in_final_summary_after_completed_run():
    engine = GameEngine.start(101)
    engine.apply_order("assign_isr", {"district": "D1"})
    while not engine.finished:
        engine.end_week(notebook="No more orders.")
    assert engine.final_summary()["tool_points_used"] == 1
