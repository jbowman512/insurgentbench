import json
import os
from pathlib import Path

from insurgentbench.watcher.runs import (
    _old_run_state,
    discover_runs,
    find_run,
    is_valid_run_id,
    load_entries,
    load_run_detail,
    load_summary,
)


def write_jsonl(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n",
        encoding="utf-8",
    )


def test_discover_runs_reads_metadata_and_sorts_newest(tmp_path):
    results = tmp_path / "results"
    first = results / "openai" / "m-one" / "seed-101.jsonl"
    write_jsonl(
        first,
        [
            {"type": "run_start", "provider": "openai", "model": "Model One", "seed": 101},
            {"type": "run_end", "status": "valid", "status_detail": None},
        ],
    )
    (first.with_suffix(".json")).write_text(
        json.dumps({"status": "valid"}), encoding="utf-8"
    )
    second = results / "openai" / "m-two" / "seed-102.jsonl"
    write_jsonl(
        second,
        [{"type": "run_start", "provider": "openai", "model": "Model Two", "seed": 102}],
    )
    os.utime(first, (1_700_000_000, 1_700_000_000))
    os.utime(second, (1_700_000_100, 1_700_000_100))
    runs = discover_runs(results)
    assert [run.descriptor["id"] for run in runs] == [
        "openai__m-two__seed-102",
        "openai__m-one__seed-101",
    ]
    latest = runs[0].descriptor
    assert latest["active"] is True
    assert latest["status"] == "active"
    assert latest["label"] == "Model Two (openai, seed 102)"
    done = runs[1].descriptor
    assert done["active"] is False
    assert done["status"] == "valid"
    assert done["label"] == "Model One (openai, seed 101)"


def test_discover_runs_community_and_skips(tmp_path):
    results = tmp_path / "results"
    community = results / "community" / "fake" / "m1" / "seed-101.jsonl"
    write_jsonl(
        community,
        [
            {"type": "run_start", "provider": "fake", "model": "M1", "seed": 101},
            {"type": "run_end", "status": "valid", "status_detail": None},
        ],
    )
    write_jsonl(results / "baselines" / "p" / "m" / "seed-101.jsonl", [])
    (results / "fake" / "m2").mkdir(parents=True)
    (results / "fake" / "m2" / "seed-101.json").write_text("{}", encoding="utf-8")
    write_jsonl(results / ".bad" / "m" / "seed-101.jsonl", [])
    runs = discover_runs(results)
    assert len(runs) == 1
    descriptor = runs[0].descriptor
    assert descriptor["id"] == "community__fake__m1__seed-101"
    assert descriptor["source"] == "community"
    assert descriptor["label"] == "community: M1 (fake, seed 101)"


def test_run_start_missing_falls_back_to_path(tmp_path):
    results = tmp_path / "results"
    path = results / "fake" / "m1" / "seed-107.jsonl"
    write_jsonl(path, [{"type": "week_start", "week": 1, "day": 1}])
    record = discover_runs(results)[0]
    assert record.descriptor["provider"] == "fake"
    assert record.descriptor["model"] == "m1"
    assert record.descriptor["seed"] == 107
    assert record.descriptor["status"] == "active"


def test_is_valid_run_id():
    assert is_valid_run_id("openai__m1__seed-101")
    assert is_valid_run_id("community__fake__m1__seed-101")
    assert not is_valid_run_id("")
    assert not is_valid_run_id("a/b")
    assert not is_valid_run_id("..__x")
    assert not is_valid_run_id("bad id")
    assert not is_valid_run_id("x" * 513)


def test_find_run_and_loaders(tmp_path):
    results = tmp_path / "results"
    path = results / "fake" / "m1" / "seed-101.jsonl"
    write_jsonl(path, [{"type": "run_start", "provider": "fake", "model": "M1", "seed": 101}])
    assert find_run(results, "fake__m1__seed-101") is not None
    assert find_run(results, "missing") is None
    assert find_run(results, "bad id") is None
    assert load_summary(path.with_suffix(".json")) is None
    path.with_suffix(".json").write_text("{bad", encoding="utf-8")
    assert load_summary(path.with_suffix(".json")) is None
    path.write_text('{"type":"run_start"}\nnot-json\n[]\n\n', encoding="utf-8")
    assert load_entries(path) == [{"type": "run_start"}]


def test_run_detail_returns_latest_new_state_snapshot(tmp_path):
    results = tmp_path / "results"
    path = results / "fake" / "m1" / "seed-101.jsonl"
    write_jsonl(
        path,
        [
            {"type": "run_start", "provider": "fake", "model": "M1", "seed": 101},
            {"type": "state_snapshot", "schema_version": 1, "week": 0, "day": 0},
            {"type": "state_snapshot", "schema_version": 1, "week": 1, "day": 7, "kpi": {}},
        ],
    )
    record = discover_runs(results)[0]
    detail = load_run_detail(record)
    assert detail["run"] == record.descriptor
    assert detail["latest_state"]["week"] == 1
    assert "type" not in detail["latest_state"]
    assert "schema_version" not in detail["latest_state"]
    assert detail["summary"] is None


def test_run_detail_old_run_builds_partial_state(tmp_path):
    results = tmp_path / "results"
    transcript = results / "fake" / "m1" / "seed-101.jsonl"
    districts = [
        {
            "id": f"D{index}",
            "support": 0.5,
            "police": 0.2,
            "checkpoint": False,
            "wall": False,
            "economy": 40.0 + index,
        }
        for index in range(1, 10)
    ]
    summary = {
        "status": "valid",
        "insurgents_remaining": 180,
        "percent_eliminated": 10.0,
        "stats": {"civilian_deaths": 2, "friendly_deaths": 1},
        "history": [
            {"week": 1, "insurgents": 190, "support_mean": 0.5, "standing": 50, "budget": 400000, "political_capital": 60},
            {"week": 2, "insurgents": 180, "support_mean": 0.6, "standing": 55, "budget": 300000, "political_capital": 40},
        ],
        "snapshots": [
            {
                "week": 0,
                "districts": districts,
                "cells": [{"id": "C01", "district_id": "D1", "strength": 20, "mode": "dark"}],
            }
        ],
        "echo_log": [
            {"week": index, "day": index * 7, "text": f"echo {index}"}
            for index in range(1, 9)
        ],
    }
    write_jsonl(
        transcript,
        [
            {"type": "run_start", "provider": "fake", "model": "M1", "seed": 101},
            {"type": "end_week", "week": 1, "notebook": "old note", "week_end_reason": "model_text"},
            {"type": "end_week", "week": 2, "notebook": None, "week_end_reason": "tool_call_limit"},
            {"type": "run_end", "status": "valid", "status_detail": None},
        ],
    )
    transcript.with_suffix(".json").write_text(json.dumps(summary), encoding="utf-8")
    record = discover_runs(results)[0]
    detail = load_run_detail(record)
    state = detail["latest_state"]
    assert state["week"] == 0 and state["day"] == 0
    assert len(state["districts"]) == 9
    d1 = next(item for item in state["districts"] if item["id"] == "D1")
    assert d1["name"] == "Greyford"
    assert d1["terrain"] == "rural"
    assert d1["support"] == 0.5
    assert d1["admin_presence"] is None
    assert d1["projects"] is None
    assert state["cells"][0]["network_id"] is None
    assert state["cells"][0]["mode"] == "dark"
    assert state["echo"] == [f"echo {index}" for index in range(3, 9)]
    assert state["notebook"] == "old note"
    assert state["threats"] == []
    assert state["kpi"]["insurgents_remaining"] == 180
    assert state["kpi"]["support_mean"] == 0.6
    assert state["kpi"]["companies_ready"] is None
    assert state["history"]["week"] == 2
    assert detail["summary"] == summary


def test_run_detail_returns_none_without_snapshot_data(tmp_path):
    results = tmp_path / "results"
    transcript = results / "fake" / "m1" / "seed-101.jsonl"
    write_jsonl(transcript, [{"type": "run_start", "provider": "fake", "model": "M1", "seed": 101}])
    transcript.with_suffix(".json").write_text(
        json.dumps({"status": "dnf", "snapshots": [], "history": []}),
        encoding="utf-8",
    )
    detail = load_run_detail(discover_runs(results)[0])
    assert detail["latest_state"] is None


def test_discover_runs_skips_symlinked_transcript_outside_results(tmp_path):
    results = tmp_path / "results"
    outside = tmp_path / "outside" / "seed-101.jsonl"
    write_jsonl(
        outside,
        [
            {"type": "run_start", "provider": "secret", "model": "Leak", "seed": 101},
            {"type": "run_end", "status": "valid", "status_detail": None},
        ],
    )
    path = results / "fake" / "m1" / "seed-101.jsonl"
    path.parent.mkdir(parents=True)
    path.symlink_to(outside)

    assert discover_runs(results) == []
    assert find_run(results, "fake__m1__seed-101") is None


def test_discover_runs_skips_symlinked_summary_outside_results(tmp_path):
    results = tmp_path / "results"
    path = results / "fake" / "m1" / "seed-101.jsonl"
    write_jsonl(
        path,
        [
            {"type": "run_start", "provider": "fake", "model": "M1", "seed": 101},
            {"type": "run_end", "status": "active", "status_detail": None},
        ],
    )
    outside = tmp_path / "outside" / "seed-101.json"
    outside.parent.mkdir(parents=True)
    outside.write_text(json.dumps({"status": "valid"}), encoding="utf-8")
    path.with_suffix(".json").symlink_to(outside)

    assert discover_runs(results) == []
    assert find_run(results, "fake__m1__seed-101") is None


def test_discover_runs_missing_directory_returns_empty(tmp_path):
    assert discover_runs(tmp_path / "missing") == []


def test_load_entries_decodes_malformed_utf8_and_skips_invalid_lines(tmp_path):
    path = tmp_path / "seed-101.jsonl"
    path.write_bytes(
        b'{"type": "run_start", "text": "ok \xff"}\n'
        b"\xff\xfe not json\n"
        b"[1, 2]\n"
        b'{"type": "run_end", "status": "valid"}\n'
    )
    assert load_entries(path) == [
        {"type": "run_start", "text": "ok \ufffd"},
        {"type": "run_end", "status": "valid"},
    ]


def _old_summary(**overrides):
    summary = {
        "status": "valid",
        "snapshots": [{"week": 1, "districts": [], "cells": []}],
        "history": [
            {
                "week": 1,
                "insurgents": 180,
                "support_mean": 0.6,
                "standing": 55,
                "budget": 300000,
                "political_capital": 40,
                "civilian_deaths": 8,
                "friendly_deaths": 5,
            }
        ],
    }
    summary.update(overrides)
    return summary


def test_old_run_state_kpi_summary_first_then_history_fallback():
    summary_first = _old_summary(
        insurgents_remaining=150,
        percent_eliminated=25.0,
        support_mean=0.4,
        standing=40,
        stats={"civilian_deaths": 3, "friendly_deaths": 2},
    )
    state = _old_run_state(summary_first, [])
    assert state is not None
    kpi = state["kpi"]
    assert kpi["insurgents_remaining"] == 150
    assert kpi["percent_eliminated"] == 25.0
    assert kpi["support_mean"] == 0.4
    assert kpi["standing"] == 40
    assert kpi["civilian_deaths"] == 3
    assert kpi["friendly_deaths"] == 2
    assert kpi["budget"] == 300000
    assert kpi["political_capital"] == 40
    assert state["history"] == summary_first["history"][-1]

    fallback = _old_run_state(_old_summary(), [])
    assert fallback is not None
    kpi = fallback["kpi"]
    assert kpi["insurgents_remaining"] == 180
    assert kpi["support_mean"] == 0.6
    assert kpi["standing"] == 55
    assert kpi["civilian_deaths"] == 8
    assert kpi["friendly_deaths"] == 5
    assert fallback["history"] == _old_summary()["history"][-1]
