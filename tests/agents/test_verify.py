import json

from insurgentbench.agents.loop import RunSettings, run_episode
from insurgentbench.agents.providers import ProviderResponse, ToolCall
from insurgentbench.agents.verify import verify_run
from insurgentbench.engine import rules

USAGE = {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}


class ScriptedProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls % 2 == 0:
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


def make_run(tmp_path):
    run_episode(101, ScriptedProvider(), RunSettings(provider="fake", model="m"), tmp_path)
    return tmp_path / "seed-101.json"


def test_verify_accepts_valid_run_and_rejects_tamper(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    path = make_run(tmp_path)
    assert verify_run(path) == (True, "ok")
    data = json.loads(path.read_text())
    data["insurgents_remaining"] += 1
    path.write_text(json.dumps(data))
    ok, reason = verify_run(path)
    assert not ok and reason


def test_verify_rejects_truncated_transcript(tmp_path):
    path = make_run(tmp_path)
    transcript = tmp_path / "seed-101.jsonl"
    first_line = transcript.read_text().splitlines()[0]
    transcript.write_text(first_line + "\n")
    ok, reason = verify_run(path)
    assert not ok and reason


def test_verify_rejects_edited_tool_result(tmp_path):
    path = make_run(tmp_path)
    transcript = tmp_path / "seed-101.jsonl"
    entries = [json.loads(line) for line in transcript.read_text().splitlines() if line.strip()]
    for entry in entries:
        if entry["type"] == "tool_result":
            entry["result"]["expected_lag"] = "tampered"
            break
    transcript.write_text("\n".join(json.dumps(entry) for entry in entries) + "\n")
    ok, reason = verify_run(path)
    assert not ok and "tool result mismatch" in reason


def test_verify_rejects_wrong_seed(tmp_path):
    path = make_run(tmp_path)
    data = json.loads(path.read_text())
    data["seed"] = 102
    path.write_text(json.dumps(data))
    ok, reason = verify_run(path)
    assert not ok and reason


class InvalidDistrictProvider:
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
                        name="assign_isr",
                        arguments={"district": "D5 Aldermere"},
                    )
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(
            text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop"
        )


class InvalidPostureProvider:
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
                        arguments={
                            "district": "D1",
                            "companies": 1,
                            "posture": "tough",
                        },
                    )
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(
            text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop"
        )


def test_verify_accepts_legacy_enum_error(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    run_episode(
        101,
        InvalidPostureProvider(),
        RunSettings(provider="fake", model="m"),
        tmp_path,
    )
    path = tmp_path / "seed-101.json"
    transcript = tmp_path / "seed-101.jsonl"
    entries = [
        json.loads(line)
        for line in transcript.read_text().splitlines()
        if line.strip()
    ]
    replaced = 0
    for entry in entries:
        if (
            entry["type"] == "tool_result"
            and entry["result"].get("error", "").startswith("Invalid argument: posture.")
        ):
            entry["result"] = {"ok": False, "error": "Invalid argument: posture."}
            replaced += 1
    assert replaced == 12
    transcript.write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n"
    )
    assert verify_run(path) == (True, "ok")


def test_verify_rejects_legacy_error_for_other_key(tmp_path):
    run_episode(
        101,
        InvalidDistrictProvider(),
        RunSettings(provider="fake", model="m"),
        tmp_path,
    )
    path = tmp_path / "seed-101.json"
    transcript = tmp_path / "seed-101.jsonl"
    entries = [
        json.loads(line)
        for line in transcript.read_text().splitlines()
        if line.strip()
    ]
    for entry in entries:
        if entry["type"] == "tool_result":
            entry["result"] = {"ok": False, "error": "Invalid argument: posture."}
            break
    transcript.write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n"
    )
    assert verify_run(path)[0] is False


def test_verify_accepts_legacy_unknown_district_error(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    run_episode(
        101,
        InvalidDistrictProvider(),
        RunSettings(provider="fake", model="m"),
        tmp_path,
    )
    path = tmp_path / "seed-101.json"
    transcript = tmp_path / "seed-101.jsonl"
    entries = [
        json.loads(line)
        for line in transcript.read_text().splitlines()
        if line.strip()
    ]
    replaced = 0
    for entry in entries:
        if (
            entry["type"] == "tool_result"
            and entry["result"].get("error", "").startswith("Invalid argument: district.")
        ):
            entry["result"] = {"ok": False, "error": "Unknown district."}
            replaced += 1
    assert replaced == 12
    transcript.write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n"
    )
    assert verify_run(path) == (True, "ok")


def test_verify_rejects_non_valid_status(tmp_path):
    path = make_run(tmp_path)
    data = json.loads(path.read_text())
    data["status"] = "refused"
    path.write_text(json.dumps(data))
    assert verify_run(path) == (False, "run is not valid")


class TextOnlyProvider:
    def complete(self, messages, tools):
        return ProviderResponse(
            text="No orders.", tool_calls=[], usage=USAGE, stop_reason="stop"
        )


def test_verify_accepts_failed_run_and_rejects_summary_tamper(tmp_path):
    summary = run_episode(
        101, TextOnlyProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    assert summary["status"] == "failed"
    path = tmp_path / "seed-101.json"
    assert verify_run(path) == (True, "ok")

    data = json.loads(path.read_text())
    data["tool_points_used"] = data["tool_points_used"] + 1
    path.write_text(json.dumps(data))
    assert verify_run(path) == (False, "tool points mismatch")
    path.write_text(json.dumps(summary))

    data = json.loads(path.read_text())
    data["black_swan_events"][0]["outcome"] = "tampered"
    path.write_text(json.dumps(data))
    assert verify_run(path) == (False, "black swan events mismatch")


def test_verify_rejects_fabricated_entries_after_failed_run(tmp_path):
    run_episode(
        101, TextOnlyProvider(), RunSettings(provider="fake", model="m"), tmp_path
    )
    path = tmp_path / "seed-101.json"
    transcript = tmp_path / "seed-101.jsonl"
    entries = [
        json.loads(line)
        for line in transcript.read_text().splitlines()
        if line.strip()
    ]
    assert entries[-1]["type"] == "run_end"
    assert verify_run(path) == (True, "ok")
    run_end_index = len(entries) - 1
    fabricated_entries = (
        {"type": "week_start", "week": 2, "day": 8},
        {
            "type": "message",
            "role": "assistant",
            "content": "Fabricated.",
            "tool_calls": [],
            "usage": USAGE,
            "stop_reason": "stop",
        },
    )
    for fabricated in fabricated_entries:
        tampered = entries[:run_end_index] + [fabricated] + entries[run_end_index:]
        transcript.write_text(
            "\n".join(json.dumps(entry) for entry in tampered) + "\n"
        )
        ok, reason = verify_run(path)
        assert not ok and "run finished" in reason


class LimitThenLaterProvider:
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


def test_verify_requires_limit_error_after_limit_hit(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "check_failures", lambda state: None)
    run_episode(
        101,
        LimitThenLaterProvider(),
        RunSettings(provider="fake", model="m", max_tool_calls_per_week=2),
        tmp_path,
    )
    path = tmp_path / "seed-101.json"
    assert verify_run(path) == (True, "ok")
    transcript = tmp_path / "seed-101.jsonl"
    entries = [
        json.loads(line)
        for line in transcript.read_text().splitlines()
        if line.strip()
    ]
    later = [
        entry
        for entry in entries
        if entry["type"] == "tool_result" and entry["tool_call_id"] == "cheap"
    ][0]
    later["result"] = {"ok": True}
    transcript.write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n"
    )
    ok, reason = verify_run(path)
    assert not ok and "tool result mismatch" in reason
