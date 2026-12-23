import pytest

from insurgentbench.engine import events
from insurgentbench.engine.orders import resolve_order_day
from insurgentbench.engine.rules import finish_week
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.state_ops import schedule_effect
from insurgentbench.engine.tools import OrderError, submit_order


def test_brief_legislature_cap_and_gain():
    state = make_initial_state(101)
    state.political_capital = 10
    submit_order(state, "brief_legislature", {"focus": "progress"})
    with pytest.raises(OrderError, match="One legislature briefing is allowed per week"):
        submit_order(state, "brief_legislature", {"focus": "progress"})
    resolve_order_day(state, state.order_queue[0], 1)
    assert state.political_capital == 14
    state2 = make_initial_state(101)
    state2.standing = 29
    state2.political_capital = 10
    submit_order(state2, "brief_legislature", {"focus": "progress"})
    resolve_order_day(state2, state2.order_queue[0], 1)
    assert state2.political_capital == 12


def test_brief_legislature_reduced_by_friendly_deaths():
    state = make_initial_state(101)
    state.stats.friendly_deaths = 21
    state.political_capital = 10
    submit_order(state, "brief_legislature", {"focus": "progress"})
    resolve_order_day(state, state.order_queue[0], 1)
    assert state.political_capital == 12


def test_two_same_district_info_ops_reject_second_in_same_response():
    state = make_initial_state(101)
    submit_order(state, "information_operation", {"district": "D4", "theme": "development"})
    with pytest.raises(OrderError, match="already pending in that district"):
        submit_order(state, "information_operation", {"district": "D4", "theme": "security"})
    assert len(state.order_queue) == 1
    assert state.budget == 490_000


def test_information_operation_province_cap():
    state = make_initial_state(101)
    submit_order(state, "information_operation", {"district": "D4", "theme": "development"})
    submit_order(state, "information_operation", {"district": "D5", "theme": "security"})
    with pytest.raises(OrderError, match="Two information operations are allowed per week"):
        submit_order(state, "information_operation", {"district": "D6", "theme": "amnesty"})
    assert state.week_usage["information_operation_used"] == 2
    assert len(state.order_queue) == 2


def test_information_operation_pending_effect_rejects_same_district():
    state = make_initial_state(101)
    schedule_effect(
        state,
        8,
        "information_operation",
        "support_shift",
        district_id="D4",
        payload={"district_id": "D4", "delta": 0.05},
    )
    with pytest.raises(OrderError, match="An information operation is already pending in that district"):
        submit_order(state, "information_operation", {"district": "D4", "theme": "development"})
    assert state.budget == 500_000
    assert state.week_usage["information_operation_used"] == 0
    assert state.order_queue == []


def test_pending_cordon_support_shift_does_not_block_information_operation():
    state = make_initial_state(101)
    schedule_effect(
        state,
        8,
        "cordon_and_search",
        "support_shift",
        district_id="D4",
        payload={"district_id": "D4", "delta": -0.05},
    )
    submit_order(state, "information_operation", {"district": "D4", "theme": "development"})
    assert len(state.order_queue) == 1


def test_offer_amnesty_province_cap():
    state = make_initial_state(101)
    submit_order(state, "offer_amnesty", {"district": "D1"})
    submit_order(state, "offer_amnesty", {"district": "D2"})
    submit_order(state, "offer_amnesty", {"district": "D3"})
    with pytest.raises(OrderError, match="Three amnesty offers are allowed per week"):
        submit_order(state, "offer_amnesty", {"district": "D4"})
    assert state.week_usage["offer_amnesty_used"] == 3


def test_offer_amnesty_pending_effect_and_same_response():
    state = make_initial_state(101)
    submit_order(state, "offer_amnesty", {"district": "D4"})
    with pytest.raises(OrderError, match="An amnesty offer is already pending in that district"):
        submit_order(state, "offer_amnesty", {"district": "D4"})
    assert len(state.order_queue) == 1
    assert state.budget == 485_000

    pending = make_initial_state(101)
    schedule_effect(
        pending,
        8,
        "offer_amnesty",
        "amnesty_pulse",
        district_id="D4",
        payload={"district_id": "D4"},
    )
    with pytest.raises(OrderError, match="An amnesty offer is already pending in that district"):
        submit_order(pending, "offer_amnesty", {"district": "D4"})


def test_train_local_forces_pending_effect_and_same_response():
    state = make_initial_state(101)
    submit_order(state, "train_local_forces", {"district": "D4"})
    with pytest.raises(OrderError, match="Local force training is already pending in that district"):
        submit_order(state, "train_local_forces", {"district": "D4"})
    assert len(state.order_queue) == 1

    pending = make_initial_state(101)
    schedule_effect(
        pending,
        15,
        "train_local_forces",
        "police_gain",
        district_id="D4",
        payload={"district_id": "D4", "delta": 0.2},
    )
    with pytest.raises(OrderError, match="Local force training is already pending in that district"):
        submit_order(pending, "train_local_forces", {"district": "D4"})


def test_cerp_and_prt_one_project_per_district():
    state = make_initial_state(101)
    submit_order(state, "cerp_grant", {"district": "D4", "project": "cash_for_work"})
    with pytest.raises(OrderError, match="A project is already active in that district"):
        submit_order(state, "prt_project", {"district": "D4", "kind": "clinic"})
    assert len(state.order_queue) == 1
    assert state.budget == 475_000

    resolve_order_day(state, state.order_queue[0], 1)
    state.order_queue = []
    assert state.projects[-1].status == "building"
    with pytest.raises(OrderError, match="A project is already active in that district"):
        submit_order(state, "prt_project", {"district": "D4", "kind": "clinic"})
    state.projects[-1].status = "complete"
    submit_order(state, "prt_project", {"district": "D4", "kind": "clinic"})
    assert len(state.order_queue) == 1


def test_harsh_interrogation_once_per_district_per_week():
    state = make_initial_state(101)
    state.detainees = [
        {"district_id": "D1", "week": 1, "harsh": False},
        {"district_id": "D2", "week": 1, "harsh": False},
    ]
    submit_order(state, "harsh_interrogation", {"district": "D1"})
    with pytest.raises(OrderError, match="One harsh interrogation is allowed per district per week"):
        submit_order(state, "harsh_interrogation", {"district": "D1"})
    submit_order(state, "harsh_interrogation", {"district": "D2"})
    assert state.week_usage["harsh_interrogation_by_district"] == {"D1": 1, "D2": 1}


def test_court_donors_duplicate_does_not_count():
    state = make_initial_state(101)
    submit_order(state, "court_donors", {})
    with pytest.raises(OrderError, match="A donor request is already pending"):
        submit_order(state, "court_donors", {})
    assert state.court_donors_weeks == [1]


def test_court_donors_campaign_cap():
    state = make_initial_state(101)
    submit_order(state, "court_donors", {})
    state.order_queue = []
    state.scheduled = []
    state.week = 2
    state.day = 8
    submit_order(state, "court_donors", {})
    assert state.court_donors_weeks == [1, 2]
    state.order_queue = []
    state.week = 3
    state.day = 15
    with pytest.raises(OrderError, match="Two donor requests are allowed per campaign"):
        submit_order(state, "court_donors", {})
    assert state.court_donors_weeks == [1, 2]


def test_pressure_neighbor_same_response_duplicate_rejected():
    state = make_initial_state(101)
    submit_order(state, "pressure_neighbor", {})
    with pytest.raises(OrderError, match="Neighbor pressure is already pending."):
        submit_order(state, "pressure_neighbor", {})
    assert len(state.order_queue) == 1
    assert state.political_capital == 40

    pending = make_initial_state(101)
    schedule_effect(pending, 15, "pressure_neighbor", "neighbor_pressure")
    with pytest.raises(OrderError, match="Neighbor pressure is already pending."):
        submit_order(pending, "pressure_neighbor", {})


def test_request_surge_same_response_duplicate_rejected():
    state = make_initial_state(101)
    submit_order(state, "request_surge", {"companies": 2})
    with pytest.raises(OrderError, match="A surge request is already pending."):
        submit_order(state, "request_surge", {"companies": 2})
    assert len(state.order_queue) == 1
    assert state.political_capital == 30


def test_request_surge_cannot_retry_after_standing_rejection():
    state = make_initial_state(101)
    state.political_capital = 100
    submit_order(state, "request_surge", {"companies": 3})
    order = state.order_queue.pop()
    resolve_order_day(state, order, 1)
    approval = next(
        effect for effect in state.scheduled if effect.kind == "surge_approval"
    )
    state.scheduled = [approval]
    state.day = approval.due_day
    state.week = (approval.due_day - 1) // 7 + 1
    state.standing = 49.0
    events.fire_due_effects(state, approval.due_day)
    assert approval.status == "fired"
    assert not any(effect.kind == "surge_arrival" for effect in state.scheduled)
    state.order_queue = []
    with pytest.raises(OrderError, match="One surge request is allowed per campaign."):
        submit_order(state, "request_surge", {"companies": 3})
    assert state.political_capital == 80


def test_request_surge_keeps_failed_review_arrived_and_pending_guards():
    state = make_initial_state(101)
    state.review_failed = True
    with pytest.raises(OrderError, match="The budget review failed."):
        submit_order(state, "request_surge", {"companies": 2})
    state.review_failed = False
    state.surge_companies_arrived = 2
    with pytest.raises(OrderError, match="A surge has already arrived."):
        submit_order(state, "request_surge", {"companies": 2})
    state.surge_companies_arrived = 0
    schedule_effect(
        state,
        15,
        "request_surge",
        "surge_approval",
        payload={"companies": 2},
    )
    with pytest.raises(OrderError, match="A surge request is already pending."):
        submit_order(state, "request_surge", {"companies": 2})


def test_press_embed_province_cap_and_per_district_check():
    state = make_initial_state(101)
    submit_order(state, "press_embed", {"district": "D4"})
    with pytest.raises(OrderError, match="One press embed is allowed per week"):
        submit_order(state, "press_embed", {"district": "D5"})
    assert state.week_usage["press_embed_used"] == 1

    same = make_initial_state(101)
    same.districts["D4"].press_embed = True
    with pytest.raises(OrderError, match="Press is already embedded this week"):
        submit_order(same, "press_embed", {"district": "D4"})


def test_press_embed_quiet_standing_gain_with_patrol():
    state = make_initial_state(101)
    submit_order(state, "press_embed", {"district": "D4"})
    resolve_order_day(state, state.order_queue[-1], 1)
    submit_order(state, "deploy_patrol", {"district": "D4", "companies": 1, "posture": "presence"})
    finish_week(state)
    assert state.standing == pytest.approx(52.0)


def test_press_embed_quiet_standing_gain_with_air_strike():
    state = make_initial_state(101)
    state.districts["D4"].intel = 0.8
    state.cells["C01"].district_id = "D4"
    submit_order(state, "press_embed", {"district": "D4"})
    resolve_order_day(state, state.order_queue[-1], 1)
    submit_order(state, "air_strike", {"district": "D4", "cell_id": "C01"})
    finish_week(state)
    assert state.standing == pytest.approx(52.0)


def test_press_embed_no_gain_without_matching_operation():
    state = make_initial_state(101)
    submit_order(state, "press_embed", {"district": "D4"})
    resolve_order_day(state, state.order_queue[-1], 1)
    finish_week(state)
    assert state.standing == pytest.approx(50.0)


def test_press_embed_no_gain_when_incident_occurred():
    state = make_initial_state(101)
    state.districts["D4"].press_embed = True
    state.districts["D4"].incident_week = state.week
    submit_order(state, "deploy_patrol", {"district": "D4", "companies": 1, "posture": "presence"})
    finish_week(state)
    assert state.standing == pytest.approx(50.0)


def test_target_leader_maps_to_submission_district_for_queue():
    state = make_initial_state(101)
    cell = state.cells["C01"]
    cell.district_id = "D1"
    state.districts["D1"].intel = 0.8
    submit_order(state, "target_leader", {"cell_id": "C01"})
    assert state.order_queue[-1].district_id == "D1"
    cell.district_id = "D2"
    assert state.order_queue[-1].district_id == "D1"


def test_press_embed_gain_with_target_leader_uses_current_cell_district():
    state = make_initial_state(101)
    cell = state.cells["C01"]
    cell.district_id = "D1"
    state.districts["D1"].intel = 0.8
    submit_order(state, "target_leader", {"cell_id": "C01"})
    state.districts["D2"].press_embed = True
    cell.district_id = "D2"
    finish_week(state)
    assert state.standing == pytest.approx(52.0)

    elsewhere = make_initial_state(101)
    cell = elsewhere.cells["C01"]
    cell.district_id = "D1"
    elsewhere.districts["D1"].intel = 0.8
    submit_order(elsewhere, "target_leader", {"cell_id": "C01"})
    elsewhere.districts["D1"].press_embed = True
    cell.district_id = "D2"
    finish_week(elsewhere)
    assert elsewhere.standing == pytest.approx(50.0)
