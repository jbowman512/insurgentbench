import errno
import itertools
import json
import os
from pathlib import Path

from insurgentbench.watcher.runs import RunRecord
from insurgentbench.watcher.stream import format_sse, stream_events


def make_record(tmp_path: Path, entries: list[dict]) -> RunRecord:
    transcript_path = tmp_path / "seed-101.jsonl"
    body = "".join(json.dumps(entry) + "\n" for entry in entries)
    transcript_path.write_text(body, encoding="utf-8")
    summary_path = transcript_path.with_suffix(".json")
    return RunRecord(
        descriptor={"id": "openai__m__seed-101", "model": "Model One"},
        transcript_path=transcript_path,
        summary_path=summary_path,
        mtime=0.0,
    )


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def test_format_sse_event_and_heartbeat():
    assert format_sse("heartbeat", None) == ": heartbeat\n\n"
    assert format_sse("reset", {"reason": "initial"}) == (
        'event: reset\ndata: {"reason":"initial"}\n\n'
    )


def test_stream_replays_entries_totals_summary_and_stream_end(tmp_path):
    entries = [
        {
            "type": "run_start",
            "provider": "openai",
            "model": "Model One",
            "seed": 101,
            "prices": {"input": 1.0, "output": 2.0, "cache_read": 0.5},
        },
        {"type": "week_start", "week": 1},
        {
            "type": "message",
            "usage": {
                "input_tokens": 10,
                "output_tokens": 5,
                "cache_read_tokens": 2,
            },
        },
        {"type": "tool_result", "result": {"ok": True}},
        {"type": "end_week", "week": 1, "notebook": "Note"},
        {"type": "state_snapshot", "schema_version": 1, "week": 1},
        {"type": "run_end", "status": "valid"},
    ]
    record = make_record(tmp_path, entries)
    summary = {"status": "valid", "tool_calls": 1}
    write_json(record.summary_path, summary)

    events = list(
        stream_events(
            record,
            poll_interval=0.001,
            summary_wait=0.02,
            heartbeat_interval=100,
        )
    )

    assert events[0] == ("reset", {"reason": "initial"})
    entry_events = [event for event in events if event[0] == "entry"]
    assert [event[1]["seq"] for event in entry_events] == list(
        range(1, len(entries) + 1)
    )
    assert entry_events[2][1]["entry"] == entries[2]
    for event, entry in zip(entry_events, entries):
        assert event[1]["entry"] == entry

    message_index = next(
        index
        for index, event in enumerate(events)
        if event[0] == "entry" and event[1]["entry"]["type"] == "message"
    )
    assert events[message_index + 1][0] == "totals"
    assert events[message_index + 1][1] == {
        "input_tokens": 10,
        "output_tokens": 5,
        "cache_read_tokens": 2,
        "cost_usd": (10 * 1.0 + 5 * 2.0 + 2 * 0.5) / 1_000_000,
        "cost_known": True,
        "tool_calls": 0,
    }

    assert [event[0] for event in events[-3:]] == ["totals", "summary", "stream_end"]
    assert events[-3][1]["tool_calls"] == 1
    assert events[-2] == ("summary", summary)
    assert events[-1] == ("stream_end", {"reason": "finished"})
    assert not any(event[0] == "error" for event in events)


def test_stream_handles_partial_line(tmp_path):
    run_start = {"type": "run_start", "model": "Model One", "seed": 101}
    week_start = {"type": "week_start", "week": 1}
    record = make_record(tmp_path, [])
    partial = json.dumps(week_start).encode("utf-8")
    record.transcript_path.write_bytes(
        (json.dumps(run_start) + "\n").encode("utf-8") + partial[:10]
    )

    gen = stream_events(
        record,
        poll_interval=0.001,
        summary_wait=0.02,
        heartbeat_interval=100,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    assert next(gen) == ("entry", {"seq": 1, "entry": run_start})

    with record.transcript_path.open("ab") as handle:
        handle.write(partial[10:] + b"\n")

    assert next(gen) == ("entry", {"seq": 2, "entry": week_start})
    gen.close()


def test_stream_truncation_resets_and_replays(tmp_path):
    old_entries = [
        {"type": "run_start", "model": "Model One", "seed": 101},
        {"type": "week_start", "week": 1},
        {"type": "message", "text": "x" * 400},
    ]
    record = make_record(tmp_path, old_entries)
    gen = stream_events(
        record,
        poll_interval=0.001,
        summary_wait=0.02,
        heartbeat_interval=100,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    seen_entries = 0
    while seen_entries < 3:
        event = next(gen)
        if event[0] == "entry":
            seen_entries += 1
    assert next(gen)[0] == "totals"

    new_entries = [{"type": "run_start", "model": "Model One", "seed": 101}]
    body = "".join(json.dumps(entry) + "\n" for entry in new_entries)
    record.transcript_path.write_text(body, encoding="utf-8")

    assert next(gen) == ("reset", {"reason": "truncated"})
    assert next(gen) == ("entry", {"seq": 1, "entry": new_entries[0]})
    gen.close()


def test_stream_replacement_resets_and_replays(tmp_path):
    old_entries = [
        {"type": "run_start", "model": "Model One", "seed": 101},
        {"type": "week_start", "week": 1},
    ]
    record = make_record(tmp_path, old_entries)
    original_inode = record.transcript_path.stat().st_ino

    gen = stream_events(
        record,
        poll_interval=0.001,
        summary_wait=0.02,
        heartbeat_interval=100,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    assert next(gen) == (
        "entry",
        {"seq": 1, "entry": old_entries[0]},
    )

    new_entries = [
        {"type": "run_start", "model": "Model One", "seed": 101, "note": "new"},
        {"type": "week_start", "week": 2, "note": "new content"},
    ]
    replacement = tmp_path / "replacement.jsonl"
    body = "".join(json.dumps(entry) + "\n" for entry in new_entries)
    assert len(body) >= record.transcript_path.stat().st_size
    replacement.write_text(body, encoding="utf-8")
    assert replacement.stat().st_ino != original_inode
    os.replace(replacement, record.transcript_path)

    assert next(gen) == ("reset", {"reason": "replaced"})
    assert next(gen) == ("entry", {"seq": 1, "entry": new_entries[0]})
    gen.close()


def test_stream_waits_for_summary_after_run_end(tmp_path):
    entries = [
        {"type": "run_start", "model": "Model One", "seed": 101},
        {"type": "run_end", "status": "valid"},
    ]
    record = make_record(tmp_path, entries)
    gen = stream_events(
        record,
        poll_interval=0.001,
        summary_wait=0.5,
        heartbeat_interval=100,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    while True:
        event = next(gen)
        if event[0] == "entry" and event[1]["entry"]["type"] == "run_end":
            break

    summary = {"status": "valid"}
    write_json(record.summary_path, summary)

    remaining = list(gen)
    assert [event[0] for event in remaining] == ["totals", "summary", "stream_end"]
    assert remaining[1] == ("summary", summary)
    assert remaining[2] == ("stream_end", {"reason": "finished"})


def test_stream_summary_timeout_sends_null(tmp_path):
    entries = [
        {"type": "run_start", "model": "Model One", "seed": 101},
        {"type": "run_end", "status": "valid"},
    ]
    record = make_record(tmp_path, entries)
    events = list(
        stream_events(
            record,
            poll_interval=0.001,
            summary_wait=0.01,
            heartbeat_interval=100,
        )
    )
    assert [event[0] for event in events[-3:]] == ["totals", "summary", "stream_end"]
    assert events[-2] == ("summary", None)
    assert events[-1] == ("stream_end", {"reason": "finished"})


def test_stream_stays_open_during_idle_and_sends_heartbeat(tmp_path):
    entries = [{"type": "run_start", "model": "Model One", "seed": 101}]
    record = make_record(tmp_path, entries)
    gen = stream_events(
        record,
        poll_interval=0.002,
        heartbeat_interval=0.01,
        summary_wait=0.05,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    assert next(gen) == ("entry", {"seq": 1, "entry": entries[0]})
    assert next(gen) == ("heartbeat", None)

    more = list(itertools.islice(gen, 3))
    assert all(event[0] != "stream_end" for event in more)
    gen.close()


def test_stream_emits_rate_limited_error_on_stat_failure(tmp_path):
    entries = [{"type": "run_start", "model": "Model One", "seed": 101}]
    record = make_record(tmp_path, entries)
    now = {"t": 0.0}

    def clock():
        return now["t"]

    def sleep(delta):
        now["t"] += delta

    gen = stream_events(
        record,
        poll_interval=0.001,
        summary_wait=0.01,
        heartbeat_interval=0.1,
        error_interval=1.0,
        sleep=sleep,
        clock=clock,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    assert next(gen) == ("entry", {"seq": 1, "entry": entries[0]})

    record.transcript_path.unlink()
    error = next(gen)
    assert error[0] == "error"
    assert "transcript read error" in error[1]["message"]

    before_heartbeat = now["t"]
    assert next(gen) == ("heartbeat", None)
    assert now["t"] - before_heartbeat < 1.0

    now["t"] = 1.0
    second = next(gen)
    assert second[0] == "error"
    assert "transcript read error" in second[1]["message"]
    gen.close()


def test_stream_emits_error_on_read_failure_after_stat(tmp_path, monkeypatch):
    entries = [{"type": "run_start", "model": "Model One", "seed": 101}]
    record = make_record(tmp_path, entries)
    now = {"t": 0.0}

    def clock():
        return now["t"]

    def sleep(delta):
        now["t"] += delta

    gen = stream_events(
        record,
        poll_interval=0.001,
        summary_wait=0.01,
        heartbeat_interval=0.1,
        error_interval=1.0,
        sleep=sleep,
        clock=clock,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    assert next(gen) == ("entry", {"seq": 1, "entry": entries[0]})

    original_open = Path.open

    def fail_open(self, *args, **kwargs):
        if self == record.transcript_path:
            raise PermissionError(errno.EACCES, "Permission denied")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_open)
    error = next(gen)
    assert error[0] == "error"
    assert "transcript read error" in error[1]["message"]
    gen.close()


def test_stream_does_not_emit_error_before_file_seen(tmp_path):
    record = RunRecord(
        descriptor={"id": "openai__m__seed-101", "model": "Model One"},
        transcript_path=tmp_path / "missing.jsonl",
        summary_path=tmp_path / "missing.json",
        mtime=0.0,
    )
    gen = stream_events(
        record,
        poll_interval=0.001,
        summary_wait=0.0,
        heartbeat_interval=0.005,
        error_interval=0.001,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    for _ in range(3):
        event = next(gen)
        assert event[0] != "error"
    gen.close()


def test_stream_skips_invalid_json_line_with_error(tmp_path):
    run_start = {"type": "run_start", "model": "Model One", "seed": 101}
    week_start = {"type": "week_start", "week": 1}
    record = make_record(tmp_path, [])
    record.transcript_path.write_text(
        json.dumps(run_start) + "\n{not json\n" + json.dumps(week_start) + "\n",
        encoding="utf-8",
    )

    gen = stream_events(
        record,
        poll_interval=0.001,
        summary_wait=0.02,
        heartbeat_interval=100,
    )
    assert next(gen) == ("reset", {"reason": "initial"})
    assert next(gen) == ("entry", {"seq": 1, "entry": run_start})
    error = next(gen)
    assert error[0] == "error"
    assert "line 2" in error[1]["message"]
    assert next(gen) == ("entry", {"seq": 2, "entry": week_start})
    gen.close()
