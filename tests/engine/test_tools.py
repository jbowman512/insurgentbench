import pytest

from insurgentbench.engine.balance import EXPECTED_LAG, TOOL_POINTS, tool_cap_text
from insurgentbench.engine.models import fresh_week_usage
from insurgentbench.engine.rules import finish_week
from insurgentbench.engine.scenarios import DISTRICTS, make_initial_state
from insurgentbench.engine.scoring import state_hash
from insurgentbench.engine.tools import TOOL_NAMES, OrderError, submit_order, tool_schemas

LOCKED_POINTS = {
    "deploy_patrol": 1, "assign_isr": 1, "press_embed": 1,
    "build_checkpoint": 2, "harsh_interrogation": 2, "cerp_grant": 2,
    "information_operation": 2, "invite_observers": 2,
    "night_raid": 3, "cordon_and_search": 3, "target_leader": 3,
    "prt_project": 3, "tribal_engagement": 3, "train_local_forces": 3,
    "offer_amnesty": 3, "court_donors": 3, "pressure_neighbor": 3,
    "brief_legislature": 3, "request_surge": 3, "air_strike": 5,
}


LOCKED_CAPS = {
    "assign_isr": "2 per week",
    "air_strike": "1 per week",
    "brief_legislature": "1 per week",
    "press_embed": "1 district per week for the province",
    "information_operation": "2 per week for the province; 1 pending per district",
    "offer_amnesty": "3 per week; 1 pending per district",
    "harsh_interrogation": "1 per district per week",
    "court_donors": "2 accepted requests per campaign; 1 pending request",
    "cerp_grant": "1 active project per district across cerp_grant and prt_project",
    "prt_project": "1 active project per district across cerp_grant and prt_project",
    "train_local_forces": "1 pending police gain per district",
    "request_surge": "1 per campaign; 1 pending request",
    "pressure_neighbor": "1 pending request",
    "tribal_engagement": "one active deal per district",
    "invite_observers": "no active observers or queued invite",
}


def test_locked_cap_text_table():
    assert set(LOCKED_CAPS) <= set(TOOL_POINTS)
    for name in TOOL_POINTS:
        assert tool_cap_text(name) == LOCKED_CAPS.get(name, "none")


def test_locked_point_table_and_tool_schemas():
    assert TOOL_POINTS == LOCKED_POINTS
    for schema in tool_schemas():
        name = schema["name"]
        assert f"Point cost: {LOCKED_POINTS[name]}" in schema["description"]
        assert f"Weekly cap: {tool_cap_text(name)}" in schema["description"]
        assert f"Expected lag: {EXPECTED_LAG[name]}" in schema["description"]


def test_locked_expected_lag_text():
    locked = {
        "deploy_patrol": "current week",
        "cordon_and_search": "current week; support shift 1 week; hold check 2 weeks",
        "night_raid": "current week; backlash 2 to 4 weeks after civilian deaths",
        "target_leader": "current week; successor 3 to 4 weeks",
        "air_strike": "current week; investigation 2 to 4 weeks",
        "assign_isr": "current week and next week",
        "build_checkpoint": "end of current week for checkpoint; end of next week for wall",
        "harsh_interrogation": "current week; scandal review 2 to 4 weeks",
        "tribal_engagement": "2 weeks",
        "cerp_grant": "1 week",
        "prt_project": "3 to 4 weeks",
        "train_local_forces": "2 to 3 weeks",
        "offer_amnesty": "1 to 2 weeks",
        "information_operation": "1 to 2 weeks",
        "press_embed": "end of current week",
        "brief_legislature": "current week",
        "request_surge": "approval 1 to 2 weeks; arrival 3 to 4 weeks after approval",
        "court_donors": "2 to 3 weeks",
        "pressure_neighbor": "2 to 4 weeks",
        "invite_observers": "arrive next week for 3 weeks",
    }
    assert EXPECTED_LAG == locked
    assert len(EXPECTED_LAG) == 20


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


def test_fresh_week_usage_defaults_and_reset():
    s = make_initial_state(101)
    assert s.week_usage == fresh_week_usage()
    assert set(s.week_usage) == {
        "isr_used",
        "strikes_used",
        "tool_calls",
        "tool_points_used",
        "brief_legislature_used",
        "press_embed_used",
        "information_operation_used",
        "offer_amnesty_used",
        "harsh_interrogation_by_district",
    }
    s.week_usage["brief_legislature_used"] = 1
    s.week_usage["harsh_interrogation_by_district"]["D1"] = 1
    finish_week(s)
    assert s.week_usage == fresh_week_usage()
    assert s.week_usage["harsh_interrogation_by_district"] == {}


def test_order_records_named_and_target_leader_districts():
    s = make_initial_state(101)
    submit_order(s, "assign_isr", {"district": "D2"})
    assert s.order_queue[-1].district_id == "D2"
    assert s.order_queue[-1].args["district"] == "D2"
    s.districts["D1"].intel = 0.8
    cell = s.cells["C01"]
    cell.district_id = "D1"
    submit_order(s, "target_leader", {"cell_id": "C01"})
    assert s.order_queue[-1].district_id == "D1"
    cell.district_id = "D3"
    assert s.order_queue[-1].district_id == "D1"
