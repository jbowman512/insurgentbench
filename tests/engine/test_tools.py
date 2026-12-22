import pytest

from insurgentbench.engine.scenarios import DISTRICTS, make_initial_state
from insurgentbench.engine.scoring import state_hash
from insurgentbench.engine.tools import TOOL_NAMES, OrderError, submit_order, tool_schemas


def test_exactly_twenty_tools():
    assert len(TOOL_NAMES) == 20
    assert [s["name"] for s in tool_schemas()] == list(TOOL_NAMES)
    assert all(s["description"] and s["parameters"]["type"] == "object" for s in tool_schemas())
    for schema in tool_schemas():
        assert schema["parameters"]["additionalProperties"] is False


def test_district_schema_has_valid_ids():
    ids = [district["id"] for district in DISTRICTS]
    district_schemas = [
        schema
        for schema in tool_schemas()
        if "district" in schema["parameters"]["properties"]
    ]
    assert district_schemas
    for schema in district_schemas:
        prop = schema["parameters"]["properties"]["district"]
        assert prop["enum"] == ids
        assert "briefing" in prop["description"]


def test_invalid_enum_error_lists_allowed_values():
    s = make_initial_state(101)
    before = state_hash(s)
    with pytest.raises(
        OrderError,
        match=r"Invalid argument: district\. Use one of: D1, D2, D3, D4, D5, D6, D7, D8, D9\.",
    ):
        submit_order(
            s,
            "deploy_patrol",
            {"district": "D5 Aldermere", "companies": 1, "posture": "presence"},
        )
    assert state_hash(s) == before
    with pytest.raises(OrderError, match=r"Use one of: 2, 3\."):
        submit_order(s, "request_surge", {"companies": 1})
    assert state_hash(s) == before
    with pytest.raises(OrderError, match=r"Invalid argument: district\. Use one of:"):
        submit_order(s, "assign_isr", {"district": "d5"})
    assert state_hash(s) == before
    with pytest.raises(OrderError, match=r"Invalid argument: district\."):
        submit_order(s, "assign_isr", {"district": 5})
    assert state_hash(s) == before


def test_unknown_district_error_lists_state_ids():
    s = make_initial_state(101)
    del s.districts["D1"]
    with pytest.raises(
        OrderError,
        match=r"Unknown district 'D1'\. Use one of: D2, D3, D4, D5, D6, D7, D8, D9\.",
    ):
        submit_order(s, "assign_isr", {"district": "D1"})


def test_submit_order_reserves_budget_and_company():
    s = make_initial_state(101)
    r = submit_order(s, "deploy_patrol", {"district": "D1", "companies": 2, "posture": "protect"})
    assert r["status"] == "queued"
    assert r["tool"] == "deploy_patrol"
    assert s.companies[0].busy_until_day == 7 and s.companies[1].busy_until_day == 7
    assert s.order_queue[-1].tool == "deploy_patrol"


@pytest.mark.parametrize("args", [
    {"district": "D1", "companies": 2, "posture": "protect", "extra": 1},
    {"district": "D1", "companies": -1, "posture": "protect"},
    {"district": "D1", "companies": True, "posture": "protect"},
    {"district": "NOPE", "companies": 1, "posture": "protect"},
])
def test_bad_args_rejected_without_state_change(args):
    s = make_initial_state(101)
    before = state_hash(s)
    with pytest.raises(OrderError):
        submit_order(s, "deploy_patrol", args)
    assert state_hash(s) == before


def test_budget_rejection_does_not_change_state():
    s = make_initial_state(101)
    s.budget = 0
    before = state_hash(s)
    with pytest.raises(OrderError):
        submit_order(s, "cerp_grant", {"district": "D1", "project": "cash_for_work"})
    assert state_hash(s) == before


def test_political_capital_rejection_does_not_change_state():
    s = make_initial_state(101)
    s.political_capital = 0
    before = state_hash(s)
    with pytest.raises(OrderError):
        submit_order(s, "pressure_neighbor", {})
    assert state_hash(s) == before


def test_isr_limit_of_two_per_week():
    s = make_initial_state(101)
    submit_order(s, "assign_isr", {"district": "D1"})
    submit_order(s, "assign_isr", {"district": "D2"})
    with pytest.raises(OrderError):
        submit_order(s, "assign_isr", {"district": "D3"})
    assert s.week_usage["isr_used"] == 2


def test_strike_limit_of_one_per_week():
    s = make_initial_state(101)
    s.districts["D1"].intel = 0.8
    s.cells["C01"].district_id = "D1"
    submit_order(s, "air_strike", {"district": "D1", "cell_id": "C01"})
    with pytest.raises(OrderError):
        submit_order(s, "air_strike", {"district": "D1", "cell_id": "C01"})
    assert s.week_usage["strikes_used"] == 1


def test_company_reservation_rejects_orders_without_idle_companies():
    s = make_initial_state(101)
    s.companies = s.companies[:2]
    submit_order(s, "deploy_patrol", {"district": "D1", "companies": 2, "posture": "protect"})
    with pytest.raises(OrderError):
        submit_order(s, "night_raid", {"district": "D1", "cell_id": "C01"})


def test_unknown_tool_and_unknown_cell_rejected():
    s = make_initial_state(101)
    with pytest.raises(OrderError):
        submit_order(s, "not_a_tool", {})
    with pytest.raises(OrderError, match="Unknown cell"):
        submit_order(s, "target_leader", {"cell_id": "C99"})
