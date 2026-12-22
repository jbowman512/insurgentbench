import json
import os
from pathlib import Path

from insurgentbench.watcher.runs import (
    discover_runs,
    find_run,
    is_valid_run_id,
    load_entries,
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
