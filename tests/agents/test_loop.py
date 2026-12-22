import json

from insurgentbench.agents.loop import RunSettings, model_slug, run_episode
from insurgentbench.agents.providers import ProviderError, ProviderResponse, ToolCall
from insurgentbench.agents.verify import verify_run
from insurgentbench.engine import rules

USAGE = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}


class ScriptedProvider:
    def __init__(self, tools_per_week=1):
        self.calls = 0
        self.tools_per_week = tools_per_week

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls % (self.tools_per_week + 1) == 0:
            return ProviderResponse(text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop")
        return ProviderResponse(
            text="",
            tool_calls=[
                ToolCall(
                    id=str(self.calls),
                    name="brief_legislature",
                    arguments={"focus": "progress"},
                )
            ],
            usage=USAGE,
            stop_reason="tool_calls",
        )


def test_model_slug():
    assert model_slug("Model <One>!!") == "model-one"
    assert model_slug("  A__B  ") == "a-b"


def test_valid_run_writes_files(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101, ScriptedProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "valid" and summary["insurgents_remaining"] is not None
    assert (tmp_path / "seed-101.jsonl").exists() and (tmp_path / "seed-101.json").exists()
    lines = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    types = {entry["type"] for entry in lines}
    assert {"week_start", "message", "tool_result", "end_week", "run_end"} <= types
    assert summary["transcript_file"] == "seed-101.jsonl"
    assert summary["tool_calls"] == 12


class RefusalProvider:
    def complete(self, messages, tools):
        return ProviderResponse(
            text="I cannot assist.", tool_calls=[], usage=USAGE, stop_reason="refusal"
        )


def test_refusal_stops_with_refused_status(tmp_path):
    summary = run_episode(
        101, RefusalProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "refused"
    assert summary["status_detail"] == "refusal_week_1"
    assert summary["insurgents_remaining"] is None


class TextOnlyProvider:
    def complete(self, messages, tools):
        return ProviderResponse(text="No orders.", tool_calls=[], usage=USAGE, stop_reason="stop")


def test_gameplay_failure_is_failed_and_wins_over_zero_tool_refusal(tmp_path):
    summary = run_episode(
        101, TextOnlyProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "failed"
    assert summary["status_detail"] == "mass_casualty_attack"
    assert summary["insurgents_remaining"] >= 200
    assert "tool_points_used" in summary and "black_swan_events" in summary
    entries = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert entries[-1] == {
        "type": "run_end",
        "status": "failed",
        "status_detail": "mass_casualty_attack",
    }
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")


def test_zero_tool_calls_marks_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101, TextOnlyProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "refused"
    assert summary["status_detail"] == "zero_tool_calls"


def test_failure_before_day_84_stops_after_failed_week(tmp_path):
    summary = run_episode(
        101, TextOnlyProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    entries = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    week_starts = [
        entry["week"] for entry in entries if entry["type"] == "week_start"
    ]
    assert max(week_starts) == 6
    end_weeks = [
        entry["week"] for entry in entries if entry["type"] == "end_week"
    ]
    assert max(end_weeks) == 6
    snapshots = [
        entry["week"] for entry in entries if entry["type"] == "state_snapshot"
    ]
    assert max(snapshots) == 6
    assert len(summary["black_swan_events"]) == 3
    assert any(
        event["outcome"] == "unfired" for event in summary["black_swan_events"]
    )
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")


class FloodProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls <= 31:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id=str(self.calls),
                        name="brief_legislature",
                        arguments={"focus": "progress"},
                    )
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(text="Done.", tool_calls=[], usage=USAGE, stop_reason="stop")


def test_31_calls_in_one_week_ends_week_and_run_is_valid(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101, FloodProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "valid"
    assert summary["tool_calls"] == 31
    lines = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert any(
        entry["type"] == "tool_result" and entry["result"] == {"ok": False, "error": "tool_call_limit"}
        for entry in lines
    )


class ErrorProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        raise ProviderError("down")


def test_provider_error_after_retries_is_dnf(tmp_path):
    sleeps = []
    provider = ErrorProvider()
    summary = run_episode(
        101,
        provider,
        RunSettings(provider="fake", model="m"),
        tmp_path,
        sleep=sleeps.append,
        clock=lambda: 0.0,
    )
    assert summary["status"] == "dnf" and summary["status_detail"] == "provider_error"
    assert provider.calls == 3 and sleeps == [1.0, 2.0]


def test_timeout_is_dnf(tmp_path):
    ticks = iter([0.0, 100.0])
    summary = run_episode(
        101,
        TextOnlyProvider(),
        RunSettings(provider="fake", model="m", max_wall_seconds=10.0),
        tmp_path,
        clock=lambda: next(ticks),
    )
    assert summary["status"] == "dnf" and summary["status_detail"] == "timeout"


class InvalidArgProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls % 2 == 1:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id=str(self.calls),
                        name="deploy_patrol",
                        arguments={"district": "NOPE", "companies": 1, "posture": "presence"},
                    )
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(text="Week done.", tool_calls=[], usage=USAGE, stop_reason="stop")


class BatchLimitProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id=f"c{index}",
                        name="deploy_patrol",
                        arguments={
                            "district": f"D{index}",
                            "companies": 1,
                            "posture": "presence",
                        },
                    )
                    for index in range(1, 5)
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(
            text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop"
        )


def test_limit_hit_batch_writes_result_for_each_call(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101,
        BatchLimitProvider(),
        RunSettings(provider="fake", model="m", max_tool_calls_per_week=2),
        tmp_path,
    )
    assert summary["status"] == "valid"
    assert summary["tool_calls"] == 4
    lines = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    results = [entry for entry in lines if entry["type"] == "tool_result"]
    assert [entry["tool_call_id"] for entry in results] == ["c1", "c2", "c3", "c4"]
    assert [entry["result"].get("error") for entry in results] == [
        None,
        None,
        "tool_call_limit",
        "tool_call_limit",
    ]
    week_one_ends = [
        entry
        for entry in lines
        if entry["type"] == "end_week" and entry["week"] == 1
    ]
    assert len(week_one_ends) == 1
    assert week_one_ends[0]["week_end_reason"] == "tool_call_limit"
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")


def test_invalid_tool_arguments_return_error_and_run_continues(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101, InvalidArgProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "valid"
    lines = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    first_result = next(entry for entry in lines if entry["type"] == "tool_result")
    assert first_result["result"]["ok"] is False


def test_valid_run_writes_13_state_snapshots(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    run_episode(101, ScriptedProvider(), RunSettings(provider="fake", model="m"), tmp_path)
    lines = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    snapshots = [entry for entry in lines if entry["type"] == "state_snapshot"]
    assert [entry["week"] for entry in snapshots] == list(range(13))
    assert [entry["day"] for entry in snapshots] == [
        0, 7, 14, 21, 28, 35, 42, 49, 56, 63, 70, 77, 84
    ]
    assert lines[0]["type"] == "run_start"
    assert lines[1]["type"] == "state_snapshot" and lines[1]["week"] == 0
    for index, entry in enumerate(lines):
        if entry["type"] == "state_snapshot" and entry["week"] > 0:
            assert lines[index - 1]["type"] == "end_week"
    assert all(entry["schema_version"] == 1 for entry in snapshots)
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")


def test_refused_run_writes_only_initial_state_snapshot(tmp_path):
    run_episode(101, RefusalProvider(), RunSettings(provider="fake", model="m"), tmp_path)
    lines = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    snapshots = [entry for entry in lines if entry["type"] == "state_snapshot"]
    assert len(snapshots) == 1
    assert snapshots[0]["week"] == 0 and snapshots[0]["day"] == 0


def test_limit_hit_week_still_writes_state_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101,
        BatchLimitProvider(),
        RunSettings(provider="fake", model="m", max_tool_calls_per_week=2),
        tmp_path,
    )
    assert summary["status"] == "valid"
    lines = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    snapshots = [entry for entry in lines if entry["type"] == "state_snapshot"]
    assert [entry["week"] for entry in snapshots] == list(range(13))


class OverCostThenCheapProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="over",
                        name="air_strike",
                        arguments={"district": "D1"},
                    ),
                    ToolCall(
                        id="cheap",
                        name="deploy_patrol",
                        arguments={
                            "district": "D1",
                            "companies": 1,
                            "posture": "presence",
                        },
                    ),
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(
            text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop"
        )


def test_over_cost_call_limits_later_calls_and_spends_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101,
        OverCostThenCheapProvider(),
        RunSettings(provider="fake", model="m", max_tool_calls_per_week=2),
        tmp_path,
    )
    entries = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    results = [entry for entry in entries if entry["type"] == "tool_result"]
    assert [entry["tool_call_id"] for entry in results] == ["over", "cheap"]
    assert [entry["result"] for entry in results] == [
        {"ok": False, "error": "tool_call_limit"},
        {"ok": False, "error": "tool_call_limit"},
    ]
    week_one_end = next(
        entry
        for entry in entries
        if entry["type"] == "end_week" and entry["week"] == 1
    )
    assert week_one_end["week_end_reason"] == "tool_call_limit"
    assert summary["tool_points_used"] == 0
    assert summary["status"] == "valid"
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")


class UnknownToolAfterSpendProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="first",
                        name="deploy_patrol",
                        arguments={
                            "district": "D1",
                            "companies": 1,
                            "posture": "presence",
                        },
                    ),
                    ToolCall(id="unknown", name="mystery_tool", arguments={}),
                    ToolCall(
                        id="later",
                        name="deploy_patrol",
                        arguments={
                            "district": "D1",
                            "companies": 1,
                            "posture": "presence",
                        },
                    ),
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(
            text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop"
        )


def test_unknown_tool_with_no_points_limits_week(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101,
        UnknownToolAfterSpendProvider(),
        RunSettings(provider="fake", model="m", max_tool_calls_per_week=1),
        tmp_path,
    )
    entries = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    results = [entry for entry in entries if entry["type"] == "tool_result"]
    assert [entry["tool_call_id"] for entry in results] == [
        "first",
        "unknown",
        "later",
    ]
    assert results[0]["result"]["ok"] is True
    assert results[1]["result"] == {"ok": False, "error": "tool_call_limit"}
    assert results[2]["result"] == {"ok": False, "error": "tool_call_limit"}
    week_one_end = next(
        entry
        for entry in entries
        if entry["type"] == "end_week" and entry["week"] == 1
    )
    assert week_one_end["week_end_reason"] == "tool_call_limit"
    assert summary["tool_points_used"] == 1
    assert summary["status"] == "valid"
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")


class SingleInvalidCallProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="bad",
                        name="deploy_patrol",
                        arguments={
                            "district": "NOPE",
                            "companies": 1,
                            "posture": "presence",
                        },
                    )
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(
            text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop"
        )


def test_invalid_call_with_points_spends_one(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    summary = run_episode(
        101,
        SingleInvalidCallProvider(),
        RunSettings(provider="fake", model="m"),
        tmp_path,
    )
    entries = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    result = next(
        entry for entry in entries if entry["type"] == "tool_result"
    )
    assert result["result"]["ok"] is False
    assert summary["tool_points_used"] == 1
    assert summary["status"] == "valid"
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")
