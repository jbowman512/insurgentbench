import json

import httpx

from insurgentbench.agents.loop import RunSettings, run_episode
from insurgentbench.agents.providers import JsonProtocolProvider, ProviderResponse
from insurgentbench.engine import insurgent
from insurgentbench.engine.engine import GameEngine
from insurgentbench.engine.events import fire_due_effects
from insurgentbench.engine.models import Grudge, Project
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.scoring import state_hash
from insurgentbench.engine.tools import OrderError, submit_order
from insurgentbench.engine.views import build_briefing


def test_planning_runs_before_the_monday_briefing(monkeypatch):
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    engine = GameEngine.start(101)
    for district in engine.state.districts.values():
        district.intel = 0.9
    assert engine.state.planned_attacks
    assert engine.briefing()["threat"]
    engine.end_week(notebook="")
    for district in engine.state.districts.values():
        district.intel = 0.9
    assert engine.state.planned_attacks
    assert engine.briefing()["threat"]


def test_initial_snapshot_is_week_zero():
    engine = GameEngine.start(101)
    assert engine.state.snapshots[0]["week"] == 0


def test_night_raid_rejects_cell_in_another_district():
    state = make_initial_state(101)
    cell = state.cells["C01"]
    wrong = next(did for did in state.districts if did != cell.district_id)
    before = state_hash(state)
    try:
        submit_order(state, "night_raid", {"district": wrong, "cell_id": "C01", "companies": 1})
    except OrderError:
        pass
    else:
        raise AssertionError("night_raid accepted a cell in another district")
    assert state_hash(state) == before


def test_destroyed_project_does_not_complete(monkeypatch):
    state = make_initial_state(101)
    state.districts["D4"].support = 0.5
    state.projects.append(
        Project(
            id="P1",
            district_id="D4",
            kind="school",
            source="prt",
            started_day=1,
            completes_day=8,
            cost=50_000,
        )
    )
    state.projects[0].status = "destroyed"
    from insurgentbench.engine.state_ops import schedule_effect

    schedule_effect(
        state,
        8,
        "prt_project",
        "project_complete",
        district_id="D4",
        payload={"project_id": "P1", "support_gain": 0.1, "economy_gain": 4},
    )
    fire_due_effects(state, 8)
    assert state.projects[0].status == "destroyed"
    assert state.districts["D4"].support == 0.5


def test_tribal_leader_counterattack_keeps_target_kind_and_lapses_deal(monkeypatch):
    state = make_initial_state(101)
    network = state.networks["N1"]
    cell = next(c for c in state.cells.values() if c.network_id == "N1")
    cell.strength = 25
    cell.mode = "active"
    district = state.districts[cell.district_id]
    district.admin_presence = 0.0
    district.tribal_deal = "active"
    state.projects = []
    network.grudge.append(
        Grudge(week=state.week, district_id=cell.district_id, op_type="night_raid", expires_week=state.week + 4)
    )
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.95)
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    insurgent.plan_insurgency(state)
    counter = next(a for a in state.planned_attacks if a.is_counterattack)
    assert counter.target_kind == "tribal_leader"
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    insurgent.resolve_attack(state, counter)
    assert district.tribal_deal == "lapsed"


def test_json_protocol_loop_sends_plain_text_messages(tmp_path):
    seen = []

    def handler(request):
        seen.append(json.loads(request.read().decode())["messages"])
        if len(seen) == 1:
            reply = '{"tool": "brief_legislature", "arguments": {"focus": "progress"}}'
        elif len(seen) == 2:
            reply = "Week notes."
        else:
            reply = "Week notes."
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": reply}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            },
        )

    provider = JsonProtocolProvider(
        "m", "https://x/v1", "k", transport=httpx.MockTransport(handler)
    )
    run_episode(101, provider, RunSettings(provider="json", model="m"), tmp_path)
    second = seen[1]
    assert all(message["role"] != "tool" for message in second)
    assert all("tool_calls" not in message for message in second)
    assistant = [m for m in second if m["role"] == "assistant"]
    assert assistant and '"tool"' in assistant[-1]["content"]
    user_results = [m for m in second if m["role"] == "user"]
    assert any("brief_legislature" in m["content"] for m in user_results)
