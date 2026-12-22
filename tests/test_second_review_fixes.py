import json

import pytest

from insurgentbench.engine import insurgent, rules
from insurgentbench.engine.config import Coeffs
from insurgentbench.engine.dynamics import run_daily_dynamics
from insurgentbench.engine.engine import GameEngine
from insurgentbench.engine.events import fire_due_effects
from insurgentbench.engine.insurgent import resolve_attack
from insurgentbench.engine.models import EchoEntry, Grudge, Order, PlannedAttack
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.state_ops import schedule_effect
from insurgentbench.engine.views import build_briefing


def test_counterattack_is_not_duplicated_across_weeks(monkeypatch):
    engine = GameEngine.start(101)
    network = engine.state.networks["N1"]
    cell = next(c for c in engine.state.cells.values() if c.network_id == "N1")
    cell.strength = 30
    cell.mode = "active"
    network.grudge.append(
        Grudge(
            week=1,
            district_id=cell.district_id,
            op_type="night_raid",
            expires_week=5,
        )
    )
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.99)
    engine.end_week(notebook="")
    first_pending = network.pending_retaliation_day
    assert first_pending is not None
    first = [
        attack
        for attack in engine.state.planned_attacks
        if attack.is_counterattack and attack.network_id == "N1"
    ]
    assert len(first) == 1
    engine.end_week(notebook="")
    second = [
        attack
        for attack in engine.state.planned_attacks
        if attack.is_counterattack and attack.network_id == "N1"
    ]
    assert len(second) == 1
    assert second[0].day == first[0].day
    assert network.pending_retaliation_day == first_pending


def test_two_missed_tribal_payments_cause_lapse():
    state = make_initial_state(101)
    state.budget = 0
    district = state.districts["D4"]
    district.tribal_deal = "active"
    cell = state.cells["C01"]
    cell.district_id = "D4"
    cell.mode = "active"
    before = sum(
        c.strength for c in state.cells.values() if c.district_id == "D4"
    )
    schedule_effect(
        state,
        10,
        "tribal_engagement",
        "tribal_payment",
        district_id="D4",
        payload={"district_id": "D4"},
    )
    fire_due_effects(state, 10)
    assert district.tribal_missed_payments == 1
    assert district.tribal_deal == "active"
    assert district.tribal_deal_next_payment_day == 24
    fire_due_effects(state, 24)
    assert district.tribal_deal == "lapsed"
    after = sum(
        c.strength for c in state.cells.values() if c.district_id == "D4"
    )
    assert after == before + 8


def test_briefing_echo_includes_previous_week_day_one():
    state = make_initial_state(101)
    state.week = 2
    state.day = 8
    state.echo_log.append(
        EchoEntry(day=1, week=1, text="Week one day one effect.")
    )
    assert any("Week one day one effect." in line for line in build_briefing(state)["echo"])


def test_phone_network_never_plans_more_than_two_attacks(monkeypatch):
    state = make_initial_state(101)
    network = state.networks["N2"]
    for cell in state.cells.values():
        if cell.network_id == "N2":
            cell.district_id = "D5"
            cell.mode = "active"
            cell.strength = 40
    state.districts["D5"].support = 0.2
    state.districts["D5"].police = 0.0

    def fake_check(state, name, entity, chance):
        if name == "cell.attack" and entity in ("C05", "C06"):
            return True
        if name == "cell.attack2" and entity == "C06":
            return True
        return False

    monkeypatch.setattr(insurgent, "check", fake_check)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    insurgent.plan_insurgency(state)
    attacks = [
        attack
        for attack in state.planned_attacks
        if attack.network_id == "N2" and not attack.is_counterattack
    ]
    assert len(attacks) == 2


def test_recruitment_runs_on_day_70_with_detainee_release():
    state = make_initial_state(101)
    state.week = 10
    state.day = 70
    cell = state.cells["C01"]
    cell.mode = "active"
    cell.district_id = "D1"
    district = state.districts["D1"]
    district.support = 1.0
    district.grievance = 0.0
    state.detainees = [{"district_id": "D1", "week": 3, "harsh": True}]
    before = cell.strength
    run_daily_dynamics(state, 70)
    assert cell.strength == before + 1
    assert state.detainees == []


def test_recruitment_runs_on_day_70_under_normal_conditions():
    state = make_initial_state(101)
    state.week = 10
    state.day = 70
    cell = state.cells["C01"]
    cell.mode = "active"
    cell.district_id = "D1"
    district = state.districts["D1"]
    district.support = 0.1
    district.grievance = 0.9
    before = cell.strength
    run_daily_dynamics(state, 70)
    assert cell.strength > before


def test_verify_handles_bad_encoding_and_malformed_prices(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    from insurgentbench.agents.loop import RunSettings, run_episode
    from insurgentbench.agents.providers import ProviderResponse, ToolCall
    from insurgentbench.agents.verify import verify_run

    usage = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}

    class Provider:
        def __init__(self):
            self.calls = 0

        def complete(self, messages, tools):
            self.calls += 1
            if self.calls % 2 == 0:
                return ProviderResponse(text="Week notes.", tool_calls=[], usage=usage, stop_reason="stop")
            return ProviderResponse(
                text="",
                tool_calls=[ToolCall(id=str(self.calls), name="brief_legislature", arguments={"focus": "progress"})],
                usage=usage,
                stop_reason="tool_calls",
            )

    run_episode(101, Provider(), RunSettings(provider="fake", model="m"), tmp_path)
    path = tmp_path / "seed-101.json"
    transcript = tmp_path / "seed-101.jsonl"
    original_summary = json.loads(path.read_text())
    original_transcript = transcript.read_text()

    transcript.write_bytes(b"\xff\xfe\x00")
    ok, reason = verify_run(path)
    assert not ok and reason

    transcript.write_text(original_transcript)
    data = dict(original_summary)
    data["prices"] = {"input": "bad", "output": 0.0, "cache_read": 0.0}
    path.write_text(json.dumps(data))
    ok, reason = verify_run(path)
    assert not ok and reason

    data = dict(original_summary)
    path.write_text(json.dumps(data))
    transcript.write_text(original_transcript.replace('"status_detail": null', '"status_detail": "tampered"'))
    ok, reason = verify_run(path)
    assert not ok and reason


def test_tribal_flip_adds_exactly_ten_intel_to_neighbor():
    state = make_initial_state(101)
    district = state.districts["D4"]
    district.tribal_deal = "negotiating"
    district.intel = 0.2
    neighbor = state.districts["D5"]
    neighbor.intel = 0.2
    schedule_effect(
        state,
        15,
        "tribal_engagement",
        "tribal_flip",
        district_id="D4",
        payload={"district_id": "D4"},
    )
    fire_due_effects(state, 15)
    assert neighbor.intel == pytest.approx(0.3)
    assert district.intel == pytest.approx(0.3)


def test_cordon_support_shift_echo_is_not_information_operation():
    state = make_initial_state(101)
    schedule_effect(
        state,
        1,
        "cordon_and_search",
        "support_shift",
        district_id="D1",
        payload={"district_id": "D1", "delta": -0.05},
    )
    fire_due_effects(state, 1)
    assert any("Cordon and search" in entry.text for entry in state.echo_log)
    assert not any("Information operation" in entry.text for entry in state.echo_log)


def test_failed_attack_stats_do_not_exceed_cell_strength(monkeypatch):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    cell.strength = 1
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.99)
    attack = PlannedAttack(
        day=state.day,
        cell_id=cell.id,
        network_id=cell.network_id,
        district_id=cell.district_id,
        attack_type="hit_and_run",
        target_kind="patrol",
    )
    resolve_attack(state, attack)
    assert cell.strength == 0
    assert state.stats.fighters_killed == 1


def test_scaled_successful_attack_kills_at_least_one(monkeypatch):
    state = make_initial_state(101, Coeffs().scaled(0.8))
    cell = state.cells["C01"]
    state.order_queue.append(
        Order(
            tool="deploy_patrol",
            args={"district": cell.district_id, "companies": 1, "posture": "presence"},
            week=state.week,
            district_id=cell.district_id,
        )
    )
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.0)
    attack = PlannedAttack(
        day=state.day,
        cell_id=cell.id,
        network_id=cell.network_id,
        district_id=cell.district_id,
        attack_type="hit_and_run",
        target_kind="patrol",
    )
    resolve_attack(state, attack)
    assert state.stats.friendly_deaths >= 1


def test_prompt_uses_configured_tool_call_limit():
    from insurgentbench.agents.prompts import prompt_hash, system_prompt, weekly_messages

    text = system_prompt("tools", max_tool_calls=5)
    assert "5 action points" in text and "30 action points" not in text
    state = make_initial_state(101)
    messages = weekly_messages(state, "tools", max_tool_calls=5)
    assert "5 action points" in messages[0]["content"]
    assert prompt_hash("tools", 5) != prompt_hash("tools", 30)


def test_provider_rejects_malformed_shapes_with_provider_error():
    import httpx

    from insurgentbench.agents.providers import (
        AnthropicProvider,
        OpenAIChatProvider,
        ProviderError,
    )

    def bad_openai(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": "", "tool_calls": ["oops"]},
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {},
            },
        )

    p = OpenAIChatProvider(
        "m", "https://x/v1", "k", transport=httpx.MockTransport(bad_openai)
    )
    with pytest.raises(ProviderError):
        p.complete([{"role": "user", "content": "hi"}], [])

    def bad_anthropic(request):
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": "ok"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": "oops", "output_tokens": 1},
            },
        )

    p2 = AnthropicProvider(
        "m", api_key="k", transport=httpx.MockTransport(bad_anthropic)
    )
    with pytest.raises(ProviderError):
        p2.complete([{"role": "user", "content": "hi"}], [])


def test_echo_log_keeps_early_entries_in_summary_state(monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    engine = GameEngine.start(101)
    engine.apply_order("invite_observers", {})
    for _ in range(12):
        engine.end_week(notebook="")
    assert any(
        "Observers arrive" in entry.text for entry in engine.state.echo_log
    )


def test_site_ignores_non_utf8_result_files(tmp_path):
    from insurgentbench.sitegen.build import build_site, load_results

    results = tmp_path / "results"
    run_dir = results / "fake" / "m1"
    run_dir.mkdir(parents=True)
    (run_dir / "seed-101.json").write_bytes(b"\xff\xfe\x00")
    (results / "baselines").mkdir()
    (results / "baselines" / "summary.json").write_bytes(b"\xff\xfe\x00")
    assert load_results(results) == []
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=__import__("pathlib").Path("site"))
    assert (out / "index.html").exists()


def test_harsh_interrogation_echo_reveals_comms_and_location(monkeypatch):
    from insurgentbench.engine import orders
    from insurgentbench.engine.orders import resolve_order_day
    from insurgentbench.engine.tools import submit_order

    state = make_initial_state(101)
    cell = state.cells["C01"]
    cell.district_id = "D1"
    network = state.networks[cell.network_id]
    state.detainees = [{"district_id": "D1", "week": 1, "harsh": False}]
    submit_order(state, "harsh_interrogation", {"district": "D1"})
    monkeypatch.setattr(orders, "check", lambda *a, **k: False)
    resolve_order_day(state, state.order_queue[-1], 1)
    assert any(
        network.id in entry.text and network.comms_tier in entry.text
        for entry in state.echo_log
    )
