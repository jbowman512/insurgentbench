import json

from insurgentbench.engine.models import EchoEntry, PlannedAttack
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.state_ops import schedule_effect
from insurgentbench.engine.views import (
    build_briefing,
    estimate_cell,
    render_briefing_text,
    snapshot,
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
