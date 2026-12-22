import json

import pytest

from insurgentbench.agents.loop import RunSettings, run_episode
from insurgentbench.agents.providers import ProviderResponse, ToolCall
from insurgentbench.agents.verify import verify_run
from insurgentbench.engine import events, insurgent, rules
from insurgentbench.engine.engine import GameEngine
from insurgentbench.engine.events import fire_due_effects
from insurgentbench.engine.models import Grudge
from insurgentbench.engine.orders import resolve_order_day
from insurgentbench.engine.scenarios import make_initial_state
from insurgentbench.engine.state_ops import add_civilian_deaths, schedule_effect
from insurgentbench.engine.tools import submit_order
from insurgentbench.engine.views import weekly_report_text

USAGE = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}


class OneOrderProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls % 2 == 0:
            return ProviderResponse(text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop")
        return ProviderResponse(
            text="",
            tool_calls=[
                ToolCall(id=str(self.calls), name="brief_legislature", arguments={"focus": "progress"})
            ],
            usage=USAGE,
            stop_reason="tool_calls",
        )


def test_provocation_mitigation_halves_funding_multiplier():
    state = make_initial_state(101)
    state.scheduled = []
    state.pressure_neighbor_succeeded = True
    schedule_effect(state, 30, "fixed_event", "fixed_neighbor_provocation", visible=False)
    fire_due_effects(state, 30)
    assert state.foreign_funding_boost_multiplier == pytest.approx(1.1)
    other = make_initial_state(101)
    other.scheduled = []
    schedule_effect(other, 30, "fixed_event", "fixed_neighbor_provocation", visible=False)
    fire_due_effects(other, 30)
    assert other.foreign_funding_boost_multiplier == pytest.approx(1.2)


def test_standing_is_average_of_attitudes_and_incident_doubles_with_press():
    state = make_initial_state(101)
    before = state.standing
    add_civilian_deaths(state, "D1", 2)
    assert state.standing == pytest.approx(sum(state.attitudes.values()) / 4)
    assert state.standing == pytest.approx(before - 3.0)
    with_press = make_initial_state(101)
    with_press.districts["D1"].press_embed = True
    add_civilian_deaths(with_press, "D1", 2)
    assert with_press.standing == pytest.approx(50.0 - 6.0)


def test_press_embed_and_observers_raise_standing_when_quiet():
    state = make_initial_state(101)
    state.districts["D1"].press_embed = True
    submit_order(state, "deploy_patrol", {"district": "D1", "companies": 1, "posture": "presence"})
    engine = GameEngine(state)
    engine.end_week(notebook="")
    assert state.standing > 50.0

    observers = make_initial_state(101)
    submit_order(observers, "invite_observers", {})
    resolve_order_day(observers, observers.order_queue[-1], 1)
    assert observers.observers_start_day == 8
    engine2 = GameEngine(observers)
    engine2.end_week(notebook="")
    assert observers.standing == pytest.approx(50.0)
    engine2.end_week(notebook="")
    assert observers.standing > 50.0


def test_tribal_deal_spreads_and_gains_intel():
    state = make_initial_state(101)
    district = state.districts["D4"]
    district.tribal_deal = "negotiating"
    before_intel = district.intel
    neighbor = state.districts["D5"]
    before_neighbor = neighbor.intel
    schedule_effect(state, 15, "tribal_engagement", "tribal_flip", district_id="D4", payload={"district_id": "D4"})
    fire_due_effects(state, 15)
    assert district.tribal_deal == "active" and neighbor.tribal_deal == "active"
    assert district.intel > before_intel and neighbor.intel > before_neighbor
    assert district.police > 0.0


def test_phone_network_is_limited_to_two_attacks_per_week(monkeypatch):
    state = make_initial_state(101)
    network = state.networks["N2"]
    for cell in state.cells.values():
        if cell.network_id == "N2":
            cell.district_id = "D5"
            cell.mode = "active"
            cell.strength = 40
    state.districts["D5"].support = 0.2
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    insurgent.plan_insurgency(state)
    attacks = [a for a in state.planned_attacks if a.network_id == "N2" and not a.is_counterattack]
    assert len(attacks) == 2


def test_phone_network_can_upgrade_to_encrypted(monkeypatch):
    state = make_initial_state(101)
    network = state.networks["N2"]
    network.commander_quality = 0.8
    network.funding = 0.7
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: a[1] == "comms.upgrade")
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    insurgent.plan_insurgency(state)
    assert network.comms_tier == "encrypted"


def test_harsh_interrogation_exposes_leader_location(monkeypatch):
    state = make_initial_state(101)
    cell = state.cells["C01"]
    cell.district_id = "D1"
    state.detainees = [{"district_id": "D1", "week": 1, "harsh": False}]
    submit_order(state, "harsh_interrogation", {"district": "D1"})
    monkeypatch.setattr("insurgentbench.engine.orders.check", lambda *a, **k: False)
    resolve_order_day(state, state.order_queue[-1], 1)
    assert state.networks[cell.network_id].leader_exposed_until_day >= state.day + 7


def test_new_grudge_replaces_pending_retaliation(monkeypatch):
    state = make_initial_state(101)
    network = state.networks["N1"]
    cell = next(c for c in state.cells.values() if c.network_id == "N1")
    cell.strength = 30
    old = Grudge(week=1, district_id=cell.district_id, op_type="night_raid", expires_week=5)
    network.grudge = [old]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    insurgent.plan_insurgency(state)
    first = next(a for a in state.planned_attacks if a.is_counterattack)
    assert first.source_week == 1
    state.week = 2
    state.day = 8
    network.grudge.append(Grudge(week=2, district_id=cell.district_id, op_type="night_raid", expires_week=6))
    insurgent.plan_insurgency(state)
    counters = [a for a in state.planned_attacks if a.is_counterattack]
    assert len(counters) == 1 and counters[0].source_week == 2


def test_weekly_report_does_not_leak_exact_hidden_total():
    state = make_initial_state(101)
    total = sum(cell.strength for cell in state.cells.values())
    report = weekly_report_text(state)
    assert str(total) not in report


class LimitProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id=f"c{i}",
                        name="brief_legislature",
                        arguments={"focus": "progress"},
                    )
                    for i in range(10)
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop")


def test_max_tool_calls_per_week_setting_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101,
        LimitProvider(),
        RunSettings(provider="fake", model="m", max_tool_calls_per_week=5),
        tmp_path,
    )
    assert summary["status"] == "valid"
    assert summary["settings"]["max_tool_calls_per_week"] == 5
    assert summary["tool_calls"] == 10


def test_verify_hardening_malformed_and_tampered(tmp_path):
    run_episode(101, OneOrderProvider(), RunSettings(provider="fake", model="m"), tmp_path)
    path = tmp_path / "seed-101.json"
    transcript_path = tmp_path / "seed-101.jsonl"
    original_summary = json.loads(path.read_text())
    original_transcript = transcript_path.read_text()

    data = dict(original_summary)
    data["stats"] = dict(original_summary["stats"])
    data["stats"]["civilian_deaths"] = 9999
    path.write_text(json.dumps(data))
    assert verify_run(path)[0] is False
    path.write_text(json.dumps(original_summary))

    data = dict(original_summary)
    data["percent_eliminated"] = (data["percent_eliminated"] or 0.0) + 1.0
    path.write_text(json.dumps(data))
    assert verify_run(path)[0] is False
    path.write_text(json.dumps(original_summary))

    data = dict(original_summary)
    data["cost_usd"] = 0.0
    data["prices"] = {"input": 1.0, "output": 2.0, "cache_read": 0.0}
    path.write_text(json.dumps(data))
    assert verify_run(path)[0] is False
    path.write_text(json.dumps(original_summary))

    data = dict(original_summary)
    data["transcript_file"] = {"bad": 1}
    path.write_text(json.dumps(data))
    assert verify_run(path)[0] is False
    path.write_text(json.dumps(original_summary))

    transcript_path.write_text(original_transcript + '{"type": "end_week", "week": 13}\n')
    ok, reason = verify_run(path)
    assert not ok and "run_end" in reason
    transcript_path.write_text(original_transcript.rstrip("\n").rsplit("\n", 1)[0] + "\n")
    ok, reason = verify_run(path)
    assert not ok and "run_end" in reason


def _write_site_run(results, provider, slug, seed, kpi=120, status="valid", source=None, transcript="seed-101.jsonl"):
    run_dir = results / provider / slug
    run_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "schema_version": 1,
        "provider": provider,
        "model": slug.upper(),
        "model_slug": slug,
        "weights": "open",
        "status": status,
        "status_detail": None,
        "stats": {"civilian_deaths": 0},
        "standing": 60.0,
        "support_mean": 0.6,
        "cost_usd": 1.5,
        "tool_calls": 4,
        "history": [
            {"week": 1, "insurgents": 200, "civilian_deaths": 0},
            {"week": 2, "insurgents": 180, "civilian_deaths": 1},
        ],
        "snapshots": [{"week": 0, "districts": [], "cells": []}],
        "echo_log": [{"day": 1, "week": 1, "text": "Echo text here."}],
        "seed": seed,
        "insurgents_remaining": kpi,
        "percent_eliminated": None if kpi is None else (200 - kpi) / 2.0,
        "final_state_hash": "x",
        "transcript_file": transcript,
    }
    if source:
        data["source"] = source
    (run_dir / f"seed-{seed}.json").write_text(json.dumps(data))
    (run_dir / f"seed-{seed}.jsonl").write_text("")
    return data


def test_site_rejects_path_traversal_and_arbitrary_copy(tmp_path):
    from insurgentbench.sitegen.build import build_site

    results = tmp_path / "results"
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET")
    data = _write_site_run(results, "fake", "m1", 101, transcript="../../../secret.txt")
    data["provider"] = "../../escaped"
    (results / "fake" / "m1" / "seed-101.json").write_text(json.dumps(data))
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=__import__("pathlib").Path("site"))
    assert not (tmp_path / "escaped__m1.html").exists()
    for path in out.rglob("*"):
        if path.is_file():
            assert "TOP SECRET" not in path.read_text(errors="ignore")


def test_site_separates_community_and_official_runs(tmp_path):
    from insurgentbench.sitegen.build import aggregate, build_site, load_results

    results = tmp_path / "results"
    _write_site_run(results, "fake", "official", 101, kpi=100)
    _write_site_run(results, "fake", "official", 102, kpi=100)
    _write_site_run(results, "fake", "other", 999, kpi=50)
    _write_site_run(results, "community", "c1", 101, kpi=120)
    community_dir = results / "community" / "fake" / "c2"
    community_dir.mkdir(parents=True)
    _write_site_run(results, "community", "c2", 101, kpi=110)
    rows = load_results(results)
    sources = {row.get("model_slug"): row.get("_source") for row in rows}
    assert sources["official"] == "official"
    assert sources["c2"] == "community"
    agg = aggregate(rows)
    official = [g for g in agg if g["model_slug"] == "official"][0]
    assert official["source"] == "official"
    non_official = [g for g in agg if g["model_slug"] == "other"]
    assert all(g["source"] == "community" for g in non_official) or non_official == []
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=__import__("pathlib").Path("site"))
    index = (out / "index.html").read_text()
    assert "Community" in index and "Replay" in index


def test_site_has_replay_chart_echo_and_methodology_tools(tmp_path):
    from insurgentbench.sitegen.build import build_site

    results = tmp_path / "results"
    _write_site_run(results, "fake", "m1", 101, kpi=100)
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=__import__("pathlib").Path("site"))
    assert (out / "replay.html").exists()
    replay = out / "runs" / "fake__m1__seed-101.replay.json"
    assert replay.exists()
    replay_data = json.loads(replay.read_text())
    assert replay_data["weeks"]
    run_page = (out / "runs" / "fake__m1__seed-101.html").read_text()
    assert "<svg" in run_page and "Echo text here." in run_page
    model_page = (out / "models" / "fake__m1.html").read_text()
    assert "<svg" in model_page and "Echo text here." in model_page
    methodology = (out / "methodology.html").read_text()
    assert "deploy_patrol" in methodology and "Submission rules" in methodology


def test_site_community_failed_only_model_stays_on_community_table(tmp_path):
    from insurgentbench.sitegen.build import aggregate, build_site, load_results

    results = tmp_path / "results"
    _write_site_run(results, "community", "c1", 101, kpi=180, status="failed")
    agg = aggregate(load_results(results))
    assert len(agg) == 1
    assert agg[0]["source"] == "community"
    assert agg[0]["valid"] == 0 and agg[0]["failed"] == 1
    assert agg[0]["median_failed"] is True and agg[0]["median_kpi"] == 180
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=__import__("pathlib").Path("site"))
    index = (out / "index.html").read_text()
    start = index.index('id="community"')
    end = index.index("</table>", start)
    community = index[start:end]
    assert "C1" in community
    assert "FAILED" in community
    assert "Failed runs" in community


class ProtocolErrorProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        return ProviderResponse(
            text="bad reply", tool_calls=[], usage=USAGE, stop_reason="stop", error="Invalid JSON."
        )


def test_repeated_protocol_errors_become_dnf(tmp_path):
    provider = ProtocolErrorProvider()
    summary = run_episode(
        101, provider, RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "dnf" and summary["status_detail"] == "protocol_error"
    assert provider.calls == 5
    assert (tmp_path / "seed-101.jsonl").exists()


class ZeroFirstWeekProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1 or self.calls % 2 == 1:
            return ProviderResponse(text="No orders this week.", tool_calls=[], usage=USAGE, stop_reason="stop")
        return ProviderResponse(
            text="",
            tool_calls=[
                ToolCall(id=str(self.calls), name="brief_legislature", arguments={"focus": "progress"})
            ],
            usage=USAGE,
            stop_reason="tool_calls",
        )


def test_single_zero_order_week_is_valid_not_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101, ZeroFirstWeekProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "valid"


class OneResponseFloodProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(id=f"c{i}", name="brief_legislature", arguments={"focus": "progress"})
                    for i in range(31)
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop")


def test_31_calls_in_one_response_are_capped(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101, OneResponseFloodProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "valid"
    assert summary["tool_calls"] == 31


def test_provocation_fires_during_full_campaign(monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    engine = GameEngine.start(101)
    for _ in range(12):
        engine.end_week(notebook="")
    event = next(
        e for e in engine.state.scheduled if e.kind == "fixed_neighbor_provocation"
    )
    assert event.status == "fired"
