import json

from insurgentbench.engine.engine import GameEngine
from insurgentbench.engine.models import EchoEntry, PlannedAttack
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.state_ops import schedule_effect
from insurgentbench.engine.views import (
    build_briefing,
    estimate_cell,
    render_briefing_text,
    snapshot,
    state_snapshot,
    threat_entries,
    ui_kpi,
    weekly_report_text,
)


def test_briefing_hides_hidden_values():
    s = make_initial_state(101)
    s.districts["D1"].support = 0.123456
    b = build_briefing(s)
    text = render_briefing_text(b)
    assert "0.123456" not in json.dumps(b) and "0.123456" not in text
    assert b["districts"][0]["support_label"] in {
        "hostile", "wary", "neutral", "cooperative", "loyal"
    }
    assert "support" not in b["districts"][0]
    assert "grievance" not in b["districts"][0]


def test_dark_cell_hidden_at_low_intel():
    s = make_initial_state(101)
    s.districts["D1"].intel = 0.3
    c = s.cells["C01"]
    c.district_id = "D1"
    c.mode = "dark"
    assert estimate_cell(s, c) is None


def test_threat_thresholds():
    s = make_initial_state(101)
    s.districts["D1"].intel = 0.60
    s.planned_attacks.append(
        PlannedAttack(
            day=s.day,
            cell_id="C01",
            network_id="N1",
            district_id="D1",
            attack_type="roadside_bomb",
            target_kind="checkpoint",
            is_counterattack=True,
        )
    )
    assert any("D1" in line for line in build_briefing(s)["threat"])
    s.planned_attacks[0].is_counterattack = False
    assert build_briefing(s)["threat"] == []


def test_echo_upcoming_and_fired_lines():
    s = make_initial_state(101)
    schedule_effect(
        s,
        s.day + 2,
        "tribal_engagement",
        "tribal_payment",
        district_id="D4",
        payload={"district_id": "D4"},
    )
    s.echo_log.append(EchoEntry(day=s.day, week=s.week, text="Earlier raid: a grievance campaign started."))
    echo = build_briefing(s)["echo"]
    assert any("Tribal payment" in line and "D4" in line for line in echo)
    assert any("Earlier raid" in line for line in echo)


def test_world_warns_one_week_before_provocation():
    s = make_initial_state(101)
    event = next(e for e in s.scheduled if e.kind == "fixed_neighbor_provocation")
    s.day = event.due_day - 1
    world = build_briefing(s)["world"]
    assert any("provocation" in line.lower() for line in world)


def test_weekly_report_and_snapshot_fields():
    s = make_initial_state(101)
    report = weekly_report_text(s)
    assert "Week 1" in report
    assert "Civilian deaths" in report
    snap = snapshot(s)
    assert snap["week"] == 1
    assert len(snap["districts"]) == 9
    assert len(snap["cells"]) == 10
    assert set(snap["districts"][0]) == {
        "id", "support", "police", "checkpoint", "wall", "economy"
    }
    assert set(snap["cells"][0]) == {"id", "district_id", "strength", "mode"}


def test_threat_entries_match_briefing_lines():
    s = make_initial_state(101)
    s.districts["D1"].intel = 0.80
    s.planned_attacks.append(
        PlannedAttack(
            day=s.day,
            cell_id="C01",
            network_id="N1",
            district_id="D1",
            attack_type="hit_and_run",
            target_kind="patrol_route",
            is_counterattack=False,
        )
    )
    entries = threat_entries(s)
    assert entries == [
        {
            "district_id": "D1",
            "target_kind": "patrol_route",
            "confidence": "high",
            "text": build_briefing(s)["threat"][0],
        }
    ]


def test_state_snapshot_initial_payload():
    s = make_initial_state(101)
    snap = state_snapshot(s, 0, 0)
    assert snap["type"] == "state_snapshot"
    assert snap["schema_version"] == 1
    assert snap["week"] == 0 and snap["day"] == 0
    assert snap["history"] is None
    assert snap["kpi"]["insurgents_remaining"] == 200
    assert snap["kpi"]["percent_eliminated"] == 0.0
    assert len(snap["districts"]) == 9
    assert set(snap["districts"][0]) == {
        "id", "name", "terrain", "majority_group", "population",
        "support", "police", "admin_presence", "economy", "isr_weeks",
        "checkpoint", "wall", "tribal_deal", "projects",
    }
    assert len(snap["cells"]) == 10
    assert set(snap["cells"][0]) == {
        "id", "network_id", "district_id", "strength", "mode"
    }
    assert snap["threats"] == []
    assert snap["echo"] == build_briefing(s)["echo"]
    assert snap["notebook"] == ""
    assert set(snap["stats"]) == {
        "civilian_deaths", "friendly_deaths", "fighters_killed",
        "fighters_captured", "fighters_recruited", "fighters_demobilized",
        "attacks_total", "aid_spent",
    }


def test_state_snapshot_after_resolved_week():
    engine = GameEngine.start(101)
    engine.end_week(notebook="Hold D6.")
    snap = state_snapshot(engine.state, 1, 7)
    assert snap["week"] == 1 and snap["day"] == 7
    assert snap["history"]["week"] == 1
    assert snap["kpi"]["insurgents_remaining"] == snap["history"]["insurgents"]
    assert abs(snap["kpi"]["support_mean"] - snap["history"]["support_mean"]) < 1e-9
    assert snap["notebook"] == "Hold D6."
    assert snap["threats"] == threat_entries(engine.state)


def test_state_snapshot_includes_dark_cells():
    s = make_initial_state(101)
    s.districts["D1"].intel = 0.2
    s.cells["C01"].district_id = "D1"
    s.cells["C01"].mode = "dark"
    snap = state_snapshot(s, 0, 0)
    cell = next(item for item in snap["cells"] if item["id"] == "C01")
    assert cell["mode"] == "dark"
    assert cell["strength"] == s.cells["C01"].strength


def test_failure_risk_has_seven_stable_lines_and_budget_warning():
    state = make_initial_state(101)
    state.budget = 0
    state.low_standing_weeks = 1
    state.hostile_district_weeks = 2
    state.districts["D1"].support = 0.1
    state.districts["D2"].support = 0.1
    state.districts["D3"].support = 0.1
    state.cells["C01"].strength -= 1
    remaining = sum(c.strength for c in state.cells.values())
    assert remaining == 199
    risk = build_briefing(state)["failure_risk"]
    assert len(risk) == 7
    assert "WARNING" in risk[0] and "$0" in risk[0]
    assert "of 25" in risk[3]
    assert "200" in risk[6] and str(remaining) not in risk[6]
    assert "Consecutive weeks below 25: 1" in risk[2]
    assert "Consecutive weeks at 3 or more: 2" in risk[5]
    assert "Failure risk:" in render_briefing_text(build_briefing(state))


def test_failure_risk_standing_does_not_round_below_floor_up_to_floor():
    state = make_initial_state(101)
    state.standing = 24.96
    risk = build_briefing(state)["failure_risk"]
    assert "Standing: 24.96." in risk[2]
    assert "Standing: 25." not in risk[2]


def test_failure_risk_has_no_budget_warning_on_final_week():
    state = make_initial_state(101)
    state.week = 12
    state.budget = 0
    risk = build_briefing(state)["failure_risk"]
    assert len(risk) == 7
    assert "$0" in risk[0]
    assert "WARNING" not in risk[0]


def test_companies_total_includes_surge_arrivals():
    state = make_initial_state(101)
    assert build_briefing(state)["companies_total"] == 6
    assert ui_kpi(state)["companies_total"] == 6
    state.surge_companies_arrived = 3
    assert build_briefing(state)["companies_total"] == 9
    assert ui_kpi(state)["companies_total"] == 9
