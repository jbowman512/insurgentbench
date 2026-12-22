# Watcher UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local read-only React watcher UI that follows an active InsurgentBench run and shows the Ops Room Timeline Dock.

**Architecture:** Add a `state_snapshot` transcript event to the run loop and update verification. Add a standard-library Python watcher server that discovers runs, serves a built React app from `ui/dist`, and streams transcript entries over SSE. Build the React UI with Vite, TypeScript, Tailwind CSS, and local shadcn-style primitives.

**Tech Stack:** Python 3.12, standard-library HTTP server and SSE, React, TypeScript, Vite, Tailwind CSS, Lucide icons, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-22-watcher-ui-design.md`

## Global Constraints

- Python 3.12 or later.
- Python runtime dependencies stay at `httpx` and `jinja2`.
- The watcher server uses only the Python standard library.
- The engine stays pure and deterministic. Do not change the state hash or KPI.
- The watcher UI is read-only. Do not add order controls or model run launch controls.
- The UI shows the observer view: exact district values and all cells.
- Tool labels are view-only. Do not change tool names, prompts, transcripts, or result files.
- All game text stays fictional. Do not show real insignia, real units, or real places.
- User-facing docs, CLI help, and commit messages use Simplified Technical English.
- Default watcher host is `127.0.0.1`, port is `8765`, results path is `results`, and UI build path is `ui/dist`.
- Add `ui/node_modules/` and `ui/dist/` to `.gitignore`.
- Make focus outlines visible. Do not use color alone for support or threat state.
- Do not add a chart library. Use a small local SVG chart.
- Do not show event text annotations on the timeline chart.

## Review Focus

These failure modes are likely to bite a real user. Each line has a test in the named task.

1. A provider call takes a long time and writes no transcript lines. The SSE stream must stay open and send heartbeats, not close after idle time. Tested in Task 6.
2. A transcript line is partial, truncated, or replaced. The stream must not emit broken JSON or duplicate cards. It must send a reset event and replay from line 1. Tested in Task 6.
3. A request uses a bad run ID or a static path with `..`. The server must return 400 or 404 and must not read files outside the results or UI directory. Tested in Task 7.
4. An old transcript has no `state_snapshot` entry, or an old summary has missing district fields. The server and UI must show partial data and `unknown` values without a crash. Tested in Tasks 4 and 9.
5. `run_end` appears before the summary file. The stream must wait for the summary, or send `summary: null` after 10 seconds, and then close with `stream_end`. Tested in Tasks 6 and 9.

## File Structure

- Modify `src/insurgentbench/engine/views.py`: add `threat_entries`, `ui_kpi`, and `state_snapshot`.
- Modify `src/insurgentbench/agents/loop.py`: write `state_snapshot` entries.
- Modify `src/insurgentbench/agents/verify.py`: accept `state_snapshot` entries.
- Modify `src/insurgentbench/cli.py`: add the `ui` command.
- Create `src/insurgentbench/watcher/__init__.py`.
- Create `src/insurgentbench/watcher/runs.py`: run discovery, path safety, summary and detail loading, old-run state fallback.
- Create `src/insurgentbench/watcher/totals.py`: running token, cost, and tool call totals.
- Create `src/insurgentbench/watcher/stream.py`: transcript tailing and SSE formatting.
- Create `src/insurgentbench/watcher/server.py`: HTTP server for static files, API routes, and SSE.
- Create `ui/` with Vite, React, TypeScript, and Tailwind:
  - `ui/package.json`, `ui/index.html`, `ui/vite.config.ts`, `ui/tsconfig.json`, `ui/vitest.config.ts`
  - `ui/src/main.tsx`, `ui/src/App.tsx`, `ui/src/index.css`
  - `ui/src/lib/types.ts`, `ui/src/lib/labels.ts`, `ui/src/lib/runState.ts`, `ui/src/lib/timeline.ts`, `ui/src/lib/api.ts`
  - `ui/src/hooks/useRunStream.ts`
  - `ui/src/components/CommandBar.tsx`, `KpiStrip.tsx`, `DistrictBoard.tsx`, `ActivityFeed.tsx`, `TimelineDock.tsx`, `SidePanels.tsx`
  - `ui/src/lib/labels.test.ts`, `ui/src/lib/runState.test.ts`, `ui/src/lib/timeline.test.ts`, `ui/src/App.test.tsx`
  - `ui/playwright.config.ts`, `ui/e2e/watcher.spec.ts`
- Modify `.gitignore`, `README.md`, `CHANGELOG.md`, and `AGENTS.md`.

---

### Task 1: State snapshot view helpers

**Files:**
- Modify: `src/insurgentbench/engine/views.py`
- Test: `tests/engine/test_views.py`

**Interfaces:**
- Consumes: existing `GameState`, `build_briefing`, `_echo_lines`, `_district_projects`, and `_confidence_label`.
- Produces:
  - `threat_entries(state: GameState) -> list[dict]`: each item has `district_id`, `target_kind`, `confidence`, and `text`.
  - `ui_kpi(state: GameState) -> dict`: keys `insurgents_remaining`, `percent_eliminated`, `support_mean`, `standing`, `budget`, `political_capital`, `companies_ready`, `companies_total`, `civilian_deaths`, and `friendly_deaths`.
  - `state_snapshot(state: GameState, week: int, day: int) -> dict`: the full `state_snapshot` event payload.

- [ ] **Step 1: Write the failing tests**

Add to `tests/engine/test_views.py`:

```python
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
```

Add `GameEngine`, `threat_entries`, and `state_snapshot` to the imports in the test file.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_views.py -v`
Expected: FAIL with `ImportError` for `threat_entries` and `state_snapshot`.

- [ ] **Step 3: Implement the helpers**

In `src/insurgentbench/engine/views.py`:

- Add `threat_entries(state: GameState) -> list[dict]`. Use the same condition as `_threat_lines`: `_within_next_week(attack.day, state)`, threshold `0.55` for counterattacks and `0.65` otherwise, and `_confidence_label(district.intel)`. Use the exact text format `Threat: attack likely in {district_id} ({district_name}) on {target_kind}; confidence {confidence}.`
- Change `_threat_lines(state)` to return `[item["text"] for item in threat_entries(state)]`.
- Add `ui_kpi(state: GameState) -> dict`. Use `sum(cell.strength for cell in state.cells.values())`, `100 * (200 - remaining) / 200`, the mean district support, `state.standing`, `state.budget`, `state.political_capital`, `companies_ready` as the count where `busy_until_day < state.day`, `len(state.companies)`, and the two casualty counts.
- Add `state_snapshot(state: GameState, week: int, day: int) -> dict`. Return the exact keys in the spec. Sort districts and cells by ID. Use `_district_projects` for projects, `math.ceil((district.isr_until_day - state.day + 1) / 7)` with `0` for expired ISR, `dataclasses.asdict(state.stats)` for stats, `state.history[-1] if state.history else None` for history, `threat_entries(state)` for threats, `_echo_lines(state)` for echo, and `state.notebook` for notebook.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_views.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/views.py tests/engine/test_views.py
git commit -m "Add watcher state snapshot helpers"
```

---

### Task 2: Emit and verify state snapshots

**Files:**
- Modify: `src/insurgentbench/agents/loop.py`
- Modify: `src/insurgentbench/agents/verify.py`
- Test: `tests/agents/test_loop.py`

**Interfaces:**
- Consumes: `views.state_snapshot` from Task 1.
- Produces: transcript entries with `type: "state_snapshot"` and the existing verification result `(bool, str)` with new transcripts accepted.

- [ ] **Step 1: Write the failing tests**

Add to `tests/agents/test_loop.py`:

```python
def test_valid_run_writes_13_state_snapshots(tmp_path):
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


def test_limit_hit_week_still_writes_state_snapshot(tmp_path):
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/agents/test_loop.py -v -k state_snapshot`
Expected: FAIL because no `state_snapshot` entries exist.

- [ ] **Step 3: Implement event emission and verification**

In `src/insurgentbench/agents/loop.py`:

- Import `state_snapshot` from `insurgentbench.engine.views`.
- After the `run_start` entry, write `state_snapshot(engine.state, 0, 0)`.
- In the `if not response.tool_calls:` branch, after `write_entry(end_week ...)`, write `state_snapshot(engine.state, week, week * 7)`.
- In the `limit_hit` branch, after `write_entry(end_week ...)`, write `state_snapshot(engine.state, week, week * 7)`.
- Do not write a snapshot on refusal, timeout, or provider error unless a week resolved.

In `src/insurgentbench/agents/verify.py`, in the transcript entry dispatch, add:

```python
elif kind == "state_snapshot":
    continue
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/agents/test_loop.py tests/agents/test_verify.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/agents/loop.py src/insurgentbench/agents/verify.py tests/agents/test_loop.py
git commit -m "Write state snapshots to the transcript"
```

---

### Task 3: Watcher run discovery

**Files:**
- Create: `src/insurgentbench/watcher/__init__.py`
- Create: `src/insurgentbench/watcher/runs.py`
- Test: `tests/watcher/test_runs.py`

**Interfaces:**
- Produces:
  - `RunRecord` frozen dataclass with fields `descriptor: dict`, `transcript_path: Path`, `summary_path: Path`, `mtime: float`.
  - `is_valid_run_id(run_id: str) -> bool`.
  - `discover_runs(results_dir: Path) -> list[RunRecord]`.
  - `find_run(results_dir: Path, run_id: str) -> RunRecord | None`.
  - `load_summary(path: Path) -> dict | None`.
  - `load_entries(path: Path) -> list[dict]`.
- Descriptor keys: `id`, `provider`, `model`, `model_slug`, `seed`, `status`, `label`, `transcript_file`, `active`, `source`.

- [ ] **Step 1: Write the failing tests**

Create `tests/watcher/test_runs.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/watcher/test_runs.py -v`
Expected: FAIL with `ModuleNotFoundError` or `ImportError`.

- [ ] **Step 3: Implement discovery and path safety**

Create `src/insurgentbench/watcher/__init__.py` as an empty file. Create `src/insurgentbench/watcher/runs.py` with:

- `SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")`
- `RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(__[A-Za-z0-9][A-Za-z0-9._-]*)*$")`
- `SEED_FILE_RE = re.compile(r"^seed-(\d+)\.jsonl$")`
- `RunRecord` dataclass as defined above.
- `is_valid_run_id(run_id)`: return false for non-string, empty, longer than 512, or no full match with `RUN_ID_RE`.
- `load_summary(path)`: return the parsed dict when the file is valid JSON and a dict. Return `None` on any read, decode, or JSON error.
- `load_entries(path)`: read UTF-8 with replacement on decode errors. Parse each non-empty line. Skip invalid JSON and non-dict values. Return the list of dicts.
- `discover_runs(results_dir)`: return `[]` when `results_dir` does not exist. Use `results_dir.rglob("seed-*.jsonl")`. For each path, get relative parts. Skip paths with a `baselines` part. Skip paths with fewer than 3 parts. Check every directory part with `SAFE_COMPONENT`. Check the filename with `SEED_FILE_RE`. Derive `provider_dir = parts[-3]`, `slug_dir = parts[-2]`, `path_seed = int(match.group(1))`, and `id = "__".join([*parts[:-1], path.stem])`. Read the first `run_start` entry with `load_entries`. Use `run_start.get("provider")` and `run_start.get("model")` when they are non-empty strings. Use `run_start.get("seed")` when it is an `int`. Fall back to the path values. Set `model_slug = slug_dir`. Set `source = "community"` when `"community"` is in `parts[:-1]`, else `"official"`. Build `label = f"{model} ({provider}, seed {seed})"` and prefix `"community: "` for community runs. Read `summary = load_summary(path.with_suffix(".json"))`. Find the last `run_end` entry. Set `active = run_end is None`. Set `status` from `summary["status"]` when it is a string, else from `run_end["status"]` when it is a string, else `"active"`. Set `mtime = path.stat().st_mtime`. Sort records by `(-mtime, descriptor["id"])`.
- `find_run(results_dir, run_id)`: return `None` when `not is_valid_run_id(run_id)`. Otherwise return the first record with `descriptor["id"] == run_id`, or `None`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/watcher/test_runs.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/watcher tests/watcher/test_runs.py
git commit -m "Add watcher run discovery"
```

---

### Task 4: Run detail and old-run fallback

**Files:**
- Modify: `src/insurgentbench/watcher/runs.py`
- Test: `tests/watcher/test_runs.py`

**Interfaces:**
- Consumes: `RunRecord`, `load_entries`, and `load_summary` from Task 3.
- Produces: `load_run_detail(record: RunRecord) -> dict` with keys `run`, `latest_state`, and `summary`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/watcher/test_runs.py`:

```python
from insurgentbench.watcher.runs import load_run_detail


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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/watcher/test_runs.py -v -k run_detail`
Expected: FAIL with `ImportError` for `load_run_detail`.

- [ ] **Step 3: Implement run detail**

In `src/insurgentbench/watcher/runs.py` add `load_run_detail(record)`:

- Read `entries = load_entries(record.transcript_path)` and `summary = load_summary(record.summary_path)`.
- Find the last entry with `type == "state_snapshot"`. When found, return a shallow copy without `type` and `schema_version`.
- When no `state_snapshot` exists, build a partial state from `summary`:
  - Use the last snapshot in `summary.get("snapshots", [])`, or return `latest_state: None` when no snapshot exists.
  - Set `week` to the snapshot `week` when it is an int, else `0`. Set `day = week * 7`.
  - Use the last history dict from `summary["history"]` when it is a list.
  - Build all 9 districts from `insurgentbench.engine.scenarios.DISTRICTS`. Merge snapshot district fields `support`, `police`, `economy`, `checkpoint`, `wall` by ID. Set `admin_presence`, `isr_weeks`, `tribal_deal`, and `projects` to `None`. Keep `id`, `name`, `terrain`, `majority_group`, and `population` from the static scenario.
  - Map snapshot cells to `{id, network_id: None, district_id, strength, mode}` sorted by `id`.
  - Build `kpi` from summary and last history row: `insurgents_remaining`, `percent_eliminated`, `support_mean`, `standing`, `budget`, `political_capital`, `companies_ready: None`, `companies_total: None`, `civilian_deaths`, and `friendly_deaths`. Use `None` for missing values.
  - Set `stats` from `summary.get("stats")` when it is a dict, else `{}`.
  - Set `echo` to the last 6 `text` values from `summary["echo_log"]` entries that are dicts with string `text`.
  - Set `notebook` to the last non-empty string `end_week.notebook` in `entries`, else `""`.
  - Set `threats` to `[]`.
- Return `{"run": record.descriptor, "latest_state": latest_state, "summary": summary}`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/watcher/test_runs.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/watcher/runs.py tests/watcher/test_runs.py
git commit -m "Add watcher run detail fallback"
```

---

### Task 5: Running totals tracker

**Files:**
- Create: `src/insurgentbench/watcher/totals.py`
- Test: `tests/watcher/test_totals.py`

**Interfaces:**
- Produces:
  - `TotalsTracker(model: str, prices: dict | None)` with methods `update(entry: dict) -> dict | None` and `snapshot() -> dict`.
  - Snapshot keys: `input_tokens`, `output_tokens`, `cache_read_tokens`, `cost_usd`, `cost_known`, `tool_calls`.

- [ ] **Step 1: Write the failing tests**

Create `tests/watcher/test_totals.py`:

```python
from insurgentbench.agents import cost
from insurgentbench.watcher.totals import TotalsTracker


def test_totals_tracks_usage_and_tool_results():
    tracker = TotalsTracker(
        "m", {"input": 1.0, "output": 2.0, "cache_read": 0.5}
    )
    totals = tracker.update(
        {"type": "message", "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 2}}
    )
    assert totals == {
        "input_tokens": 10,
        "output_tokens": 5,
        "cache_read_tokens": 2,
        "cost_usd": 21 / 1_000_000,
        "cost_known": True,
        "tool_calls": 0,
    }
    assert tracker.update({"type": "tool_result", "result": {"ok": True}}) is None
    totals = tracker.update(
        {"type": "message", "usage": {"input_tokens": 4, "output_tokens": 1, "cache_read_tokens": 0}}
    )
    assert totals["input_tokens"] == 14
    assert totals["output_tokens"] == 6
    assert totals["tool_calls"] == 1
    assert totals["cost_usd"] == (14 * 1.0 + 6 * 2.0 + 2 * 0.5) / 1_000_000


def test_totals_cost_unknown_without_prices(monkeypatch):
    monkeypatch.setattr(cost, "PRICES", {})
    tracker = TotalsTracker("model-with-no-price", None)
    totals = tracker.update(
        {"type": "message", "usage": {"input_tokens": 7, "output_tokens": 3, "cache_read_tokens": 0}}
    )
    assert totals["cost_known"] is False
    assert totals["cost_usd"] is None
    assert totals["input_tokens"] == 7
    assert tracker.snapshot()["tool_calls"] == 0
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/watcher/test_totals.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the tracker**

Create `src/insurgentbench/watcher/totals.py`:

- Import `compute_cost` from `insurgentbench.agents.cost`.
- In `TotalsTracker.__init__`, store `model`, `prices`, token counters at `0`, and `tool_calls = 0`.
- In `update(entry)`:
  - For `entry.get("type") == "message"`, read `usage = entry.get("usage")`. Add `int(usage.get(key, 0) or 0)` for the three token keys when `usage` is a dict.
  - For `entry.get("type") == "tool_result"`, increment `tool_calls` by `1`.
  - Return `snapshot()` only for `message` entries. Return `None` for all other entry types.
- In `snapshot()`, compute `cost = compute_cost(self.model, token_dict, self.prices)`. Return the exact keys with `cost_known = cost is not None` and `cost_usd = cost`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/watcher/test_totals.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/watcher/totals.py tests/watcher/test_totals.py
git commit -m "Add watcher totals tracker"
```

---

### Task 6: Transcript stream and SSE framing

**Files:**
- Create: `src/insurgentbench/watcher/stream.py`
- Test: `tests/watcher/test_stream.py`

**Interfaces:**
- Consumes: `RunRecord`, `load_summary` from Tasks 3 and 4, and `TotalsTracker` from Task 5.
- Produces:
  - `format_sse(event: str, data: dict | None) -> str`.
  - `stream_events(record: RunRecord, *, poll_interval: float = 0.1, summary_wait: float = 10.0, heartbeat_interval: float = 15.0, sleep=time.sleep, clock=time.monotonic) -> Iterator[tuple[str, dict | None]]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/watcher/test_stream.py` with helper functions to write transcripts and summaries. Tests:

```python
def test_format_sse_event_and_heartbeat():
    assert format_sse("heartbeat", None) == ": heartbeat\n\n"
    assert format_sse("reset", {"reason": "initial"}) == (
        'event: reset\ndata: {"reason":"initial"}\n\n'
    )


def test_stream_replays_entries_totals_summary_and_stream_end(tmp_path):
    # Build a completed transcript: run_start, week_start, message with usage,
    # tool_result, end_week, state_snapshot, run_end. Write a valid summary file.
    # Use stream_events(record, poll_interval=0.001, summary_wait=0.02,
    # heartbeat_interval=100).
    # Assert:
    # - the first event is ("reset", {"reason": "initial"})
    # - seq values for entry events are 1, 2, ...
    # - a ("totals", ...) event follows the message entry
    # - the last three events are ("totals", ...), ("summary", summary), ("stream_end", {"reason": "finished"})
    # - the summary event equals the parsed JSON summary file


def test_stream_handles_partial_line(tmp_path):
    # Write run_start line plus a partial week_start line without a newline.
    # First next(gen) returns reset. Second returns entry seq 1 (run_start).
    # Append the rest of the week_start line and newline.
    # Third next(gen) returns entry seq 2 with week_start.
    # Assert no error event was emitted for the partial line.


def test_stream_truncation_resets_and_replays(tmp_path):
    # Use an active transcript with run_start, week_start, message. No run_end.
    # Consume reset and three entry events.
    # Rewrite the transcript with shorter valid content.
    # Next event is ("reset", {"reason": "truncated"}).
    # The next entry has seq 1 and replays from line 1.


def test_stream_replacement_resets_and_replays(tmp_path):
    # Use an active transcript and consume one entry.
    # os.replace a new file with a new inode and content at least as long.
    # Next event is ("reset", {"reason": "replaced"}).
    # The next entry has seq 1 and replays from line 1.


def test_stream_waits_for_summary_after_run_end(tmp_path):
    # Transcript includes run_end but no summary file.
    # Consume events until the run_end entry.
    # Write a valid summary file.
    # Remaining events are totals, summary (dict), stream_end.


def test_stream_summary_timeout_sends_null(tmp_path):
    # Transcript includes run_end and no summary file.
    # Use summary_wait=0.01.
    # Final events are totals, ("summary", None), ("stream_end", {"reason": "finished"}).


def test_stream_stays_open_during_idle_and_sends_heartbeat(tmp_path):
    # Active transcript with run_start only. No run_end.
    # Create stream_events(record, poll_interval=0.002, heartbeat_interval=0.01,
    # summary_wait=0.05).
    # Consume reset and run_start entry. Next event is ("heartbeat", None).
    # Use itertools.islice to take a few more events and assert no stream_end.


def test_stream_skips_invalid_json_line_with_error(tmp_path):
    # Transcript has valid run_start line, bad JSON line, valid week_start line.
    # Events: reset, entry seq 1, error with "line 2" in message, entry seq 2.
    # seq counts only emitted valid entries.
```

Use `os.utime` only when needed. Use `time` only for tiny poll intervals.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/watcher/test_stream.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement SSE formatting and stream tailing**

Create `src/insurgentbench/watcher/stream.py`:

- `format_sse(event, data)`: return `": heartbeat\n\n"` when `event == "heartbeat"`. Otherwise return `"event: " + event + "\ndata: " + json.dumps(data, separators=(",", ":")) + "\n\n"`.
- `stream_events(record, ...)` is a generator that:
  - Starts with `yield ("reset", {"reason": "initial"})`.
  - Tracks `seq = 0`, `line_no = 0`, `offset = 0`, `buffer = b""`, `inode = None`, `tracker = None`, `run_end_seen = False`, and `last_emit = clock()`.
  - Polls `record.transcript_path` with binary reads. Keeps a byte offset and decodes only complete newline-delimited lines. Keeps partial bytes in `buffer`.
  - On a new inode after the first read: close the old file, yield `("reset", {"reason": "replaced"})`, reset `seq`, `line_no`, `offset`, `buffer`, `tracker`, and `run_end_seen`, then replay from byte 0.
  - When the file size is smaller than `offset`: seek to 0, yield `("reset", {"reason": "truncated"})`, and reset the same state before replay.
  - For each complete line, increment `line_no`, skip blank lines, decode UTF-8 with `errors="replace"`, parse JSON. If invalid JSON or not a dict, yield `("error", {"message": f"invalid transcript line {line_no}"})` and continue.
  - For a valid entry: increment `seq`. On `run_start`, create `TotalsTracker(entry.get("model") or record.descriptor["model"], entry.get("prices"))`. On `message`, call tracker update and yield the entry event, then yield `("totals", totals)` when totals is not `None`. On other entries, call tracker update when a tracker exists and the entry is `tool_result`. Yield `("entry", {"seq": seq, "entry": entry})` before the totals event.
  - When an entry has `type == "run_end"`, set `run_end_seen = True`, yield the entry event, then leave the read loop and enter the summary wait.
  - During summary wait: poll `record.summary_path` until `load_summary` returns a dict or `clock()` has advanced by `summary_wait`. On a valid summary, yield `("totals", tracker.snapshot() if tracker else zero_totals())`, then `("summary", summary)`, then `("stream_end", {"reason": "finished"})`, and return. On timeout, yield the same totals event, then `("summary", None)`, then `("stream_end", {"reason": "finished"})`, and return.
  - When no complete line is available and `run_end_seen` is false, check `clock() - last_emit >= heartbeat_interval`. If true, yield `("heartbeat", None)` and update `last_emit`. Otherwise call `sleep(poll_interval)`.
  - Update `last_emit = clock()` after any non-heartbeat yield when control returns to the generator.
  - Use a tiny helper `zero_totals()` only when the tracker is still `None`. Keep it inside `stream.py`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/watcher/test_stream.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/watcher/stream.py tests/watcher/test_stream.py
git commit -m "Add watcher transcript stream"
```

---

### Task 7: Watcher HTTP server and CLI command

**Files:**
- Create: `src/insurgentbench/watcher/server.py`
- Modify: `src/insurgentbench/cli.py`
- Test: `tests/watcher/test_server.py`

**Interfaces:**
- Consumes: Tasks 3, 4, and 6.
- Produces:
  - `create_server(results_dir: Path, ui_dist: Path, host: str = "127.0.0.1", port: int = 8765, stream_options: dict | None = None) -> ThreadingHTTPServer`.
  - CLI command `insurgentbench ui --results results --ui-dist ui/dist --host 127.0.0.1 --port 8765`.

- [ ] **Step 1: Write the failing tests**

Create `tests/watcher/test_server.py`:

```python
import http.client
import json
import threading
from pathlib import Path

import pytest

from insurgentbench import cli
from insurgentbench.watcher.server import create_server


def make_fixture(tmp_path):
    results = tmp_path / "results"
    transcript = results / "fake" / "m1" / "seed-101.jsonl"
    transcript.parent.mkdir(parents=True)
    entries = [
        {"type": "run_start", "provider": "fake", "model": "M1", "seed": 101, "prices": {"input": 1.0, "output": 2.0, "cache_read": 0.0}},
        {"type": "state_snapshot", "schema_version": 1, "week": 0, "day": 0, "kpi": {}, "districts": [], "cells": [], "threats": [], "echo": [], "history": None, "stats": {}, "notebook": ""},
        {"type": "week_start", "week": 1, "day": 1},
        {"type": "message", "role": "assistant", "content": "", "tool_calls": [{"id": "c1", "name": "air_strike", "arguments": {"district": "D1", "cell_id": "C01"}}], "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}, "stop_reason": "tool_calls"},
        {"type": "tool_result", "week": 1, "tool_call_id": "c1", "name": "air_strike", "arguments": {"district": "D1", "cell_id": "C01"}, "result": {"ok": True, "status": "queued", "expected_lag": "2 to 4 weeks"}},
        {"type": "end_week", "week": 1, "notebook": "Note.", "week_end_reason": "model_text"},
        {"type": "run_end", "status": "valid", "status_detail": None},
    ]
    transcript.write_text("\n".join(json.dumps(entry) for entry in entries) + "\n", encoding="utf-8")
    summary = {"status": "valid", "tokens": {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}, "tool_calls": 1, "cost_usd": 20 / 1_000_000}
    transcript.with_suffix(".json").write_text(json.dumps(summary), encoding="utf-8")
    ui_dist = tmp_path / "ui_dist"
    (ui_dist / "assets").mkdir(parents=True)
    (ui_dist / "index.html").write_text("<html>watcher</html>", encoding="utf-8")
    (ui_dist / "assets" / "app.js").write_text("console.log('ui');", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("TOP SECRET", encoding="utf-8")
    return results, ui_dist


@pytest.fixture
def server(tmp_path):
    results, ui_dist = make_fixture(tmp_path)
    httpd = create_server(
        results,
        ui_dist,
        port=0,
        stream_options={"poll_interval": 0.001, "summary_wait": 0.02, "heartbeat_interval": 100},
    )
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=2)


def request(server, method, path):
    host, port = server.server_address
    conn = http.client.HTTPConnection(host, port, timeout=5)
    conn.request(method, path)
    response = conn.getresponse()
    body = response.read()
    headers = dict(response.getheaders())
    conn.close()
    return response.status, headers, body


def test_api_runs_detail_and_errors(server):
    status, _, body = request(server, "GET", "/api/runs")
    assert status == 200
    runs = json.loads(body)["runs"]
    assert runs[0]["id"] == "fake__m1__seed-101"
    status, _, body = request(server, "GET", "/api/runs/fake__m1__seed-101")
    assert status == 200
    detail = json.loads(body)
    assert detail["run"]["id"] == "fake__m1__seed-101"
    assert detail["latest_state"]["week"] == 0
    assert detail["summary"]["status"] == "valid"
    assert request(server, "GET", "/api/runs/bad%20id")[0] == 400
    assert request(server, "GET", "/api/runs/missing")[0] == 404
    assert request(server, "POST", "/api/runs")[0] == 405


def test_stream_endpoint_replays_and_finishes(server):
    status, headers, body = request(server, "GET", "/api/runs/fake__m1__seed-101/stream")
    assert status == 200
    assert headers["Content-Type"].startswith("text/event-stream")
    assert headers["Cache-Control"] == "no-cache"
    text = body.decode("utf-8")
    names = [line.split(": ", 1)[1] for line in text.splitlines() if line.startswith("event: ")]
    assert names[0] == "run"
    assert names[1] == "reset"
    assert names[-3:] == ["totals", "summary", "stream_end"]
    assert "event: entry" in text
    assert "event: totals" in text


def test_static_files_and_path_safety(server):
    status, headers, body = request(server, "GET", "/")
    assert status == 200 and b"watcher" in body
    assert headers["Content-Type"].startswith("text/html")
    status, _, body = request(server, "GET", "/assets/app.js")
    assert status == 200 and b"console.log" in body
    status, _, body = request(server, "GET", "/some/client/path")
    assert status == 200 and b"watcher" in body
    status, _, body = request(server, "GET", "/assets/%2e%2e/secret.txt")
    assert status == 404 and b"TOP SECRET" not in body
    status, _, body = request(server, "GET", "/api/runs/..%2Fsecret.txt")
    assert status in (400, 404) and b"TOP SECRET" not in body


def test_cli_ui_missing_build_returns_two(tmp_path, capsys):
    results, _ = make_fixture(tmp_path)
    code = cli.main(["ui", "--results", str(results), "--ui-dist", str(tmp_path / "missing")])
    assert code == 2
    err = capsys.readouterr().err
    assert "UI build not found" in err and "npm run build" in err


def test_cli_ui_starts_server(tmp_path, monkeypatch, capsys):
    results, ui_dist = make_fixture(tmp_path)
    captured = {}

    class FakeServer:
        server_address = ("127.0.0.1", 8765)

        def serve_forever(self):
            captured["served"] = True

        def server_close(self):
            captured["closed"] = True

    def fake_create_server(results_dir, ui_dist_arg, host="127.0.0.1", port=8765, stream_options=None):
        captured.update(results=results_dir, ui=ui_dist_arg, host=host, port=port)
        return FakeServer()

    monkeypatch.setattr("insurgentbench.watcher.server.create_server", fake_create_server)
    code = cli.main(["ui", "--results", str(results), "--ui-dist", str(ui_dist)])
    assert code == 0
    assert captured == {
        "results": results,
        "ui": ui_dist,
        "host": "127.0.0.1",
        "port": 8765,
        "served": True,
        "closed": True,
    }
    assert "http://127.0.0.1:8765/" in capsys.readouterr().out
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/watcher/test_server.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement server and CLI**

Create `src/insurgentbench/watcher/server.py`:

- Define `WatcherServer(ThreadingHTTPServer)` with attributes `results_dir`, `ui_dist`, and `stream_options`.
- Define `create_server(results_dir, ui_dist, host="127.0.0.1", port=8765, stream_options=None)`. Bind and return `WatcherServer((host, port), WatcherHandler)`. Set the three attributes on the server.
- Define `WatcherHandler(BaseHTTPRequestHandler)`:
  - `do_GET`:
    - Parse the URL with `urllib.parse.urlparse` and `unquote`.
    - Match `/api/runs` exactly. Return JSON `{"runs": [record.descriptor for record in discover_runs(results_dir)]}`.
    - Match `/api/runs/<id>` and `/api/runs/<id>/stream` with one regex. When the ID fails `is_valid_run_id`, send 400 JSON `{"error": "invalid run id"}`. When `find_run` returns `None`, send 404 JSON `{"error": "unknown run"}`.
    - For the detail route, send 200 JSON with `load_run_detail(record)`.
    - For the stream route, send `200` with headers `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`, and `Connection: close`. Write `format_sse("run", record.descriptor)` and flush. Iterate `stream_events(record, **self.server.stream_options)`, write `format_sse(event, data)`, and flush. Catch `BrokenPipeError` and `ConnectionResetError` and return. Set `self.close_connection = True`.
    - For other paths, serve static files from `self.server.ui_dist`. Unquote the path, strip the leading slash, and resolve the candidate path. If the resolved path is outside `ui_dist`, send 404. When the candidate is an existing file, serve it with `mimetypes.guess_type`. Otherwise serve `ui_dist/index.html` with 200. If `index.html` is missing, send 404.
  - `do_POST`, `do_PUT`, `do_DELETE`, and `do_PATCH` send 405 JSON `{"error": "method not allowed"}`.
  - Send JSON with `Content-Type: application/json`, `Content-Length`, and `Connection: close`.

In `src/insurgentbench/cli.py`:

- Add `_command_ui(args) -> int`. Check `(Path(args.ui_dist) / "index.html").is_file()`. If missing, print `UI build not found at {path}. Run npm run build in ui/.` to stderr and return 2.
- Import `create_server` inside the function from `insurgentbench.watcher.server`. Call `create_server(Path(args.results), Path(args.ui_dist), args.host, args.port)`.
- Print `Watcher UI: http://{args.host}:{server.server_address[1]}/` to stdout.
- Call `server.serve_forever()` inside `try`, catch `KeyboardInterrupt`, and call `server.server_close()` in `finally`. Return 0.
- Add the `ui` subparser with `--results` default `"results"`, `--ui-dist` default `"ui/dist"`, `--host` default `"127.0.0.1"`, and `--port` type int default `8765`. Set `func=_command_ui`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/watcher/test_server.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/watcher/server.py src/insurgentbench/cli.py tests/watcher/test_server.py
git commit -m "Add watcher server and ui command"
```

---

### Task 8: UI scaffold, Tailwind, and human labels

**Files:**
- Create: `ui/package.json`, `ui/index.html`, `ui/vite.config.ts`, `ui/tsconfig.json`, `ui/vitest.config.ts`
- Create: `ui/src/main.tsx`, `ui/src/App.tsx`, `ui/src/index.css`
- Create: `ui/src/lib/labels.ts`, `ui/src/lib/labels.test.ts`
- Modify: `.gitignore`

**Interfaces:**
- Produces:
  - `TOOL_LABELS: Record<string, string>` with all 20 tool names.
  - `toolLabel(name: string): string`.
  - `formatToolArgs(args: Record<string, unknown>, districtNames?: Record<string, string>): string`.
  - `MODE_LABELS` and `modeLabel(mode: string): string`.
  - `supportLabel(value: number): string` and `supportTone(value: number): "low" | "mid" | "good"`.

- [ ] **Step 1: Scaffold the UI project and write the failing label tests**

Create `ui/package.json` with scripts:

```json
{
  "scripts": {
    "dev": "vite",
    "build": "tsc --noEmit && vite build",
    "preview": "vite preview",
    "typecheck": "tsc --noEmit",
    "test": "vitest run",
    "test:e2e": "playwright test"
  }
}
```

Add dependencies: `react`, `react-dom`, `lucide-react`. Add dev dependencies: `@vitejs/plugin-react`, `vite`, `typescript`, `@types/react`, `@types/react-dom`, `tailwindcss`, `@tailwindcss/vite`, `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/user-event`, `@playwright/test`. Use compatible current versions. Run `npm install` inside `ui/`.

Create minimal `ui/index.html`, `ui/vite.config.ts` with `react()` and `tailwindcss()` plugins, `ui/tsconfig.json` with strict mode and `jsx: "react-jsx"`, `ui/vitest.config.ts` with `environment: "jsdom"` and `include: ["src/**/*.test.{ts,tsx}"]`, `ui/src/index.css` with `@import "tailwindcss";`, `ui/src/main.tsx`, and a placeholder `ui/src/App.tsx`.

Add to `.gitignore`:

```text
# Watcher UI build and dependencies
ui/node_modules/
ui/dist/
```

Create `ui/src/lib/labels.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { formatToolArgs, modeLabel, supportLabel, supportTone, toolLabel } from "./labels";

describe("tool labels", () => {
  it("maps all 20 tools", () => {
    const expected = {
      deploy_patrol: "Deployed patrol",
      cordon_and_search: "Conducted cordon and search",
      night_raid: "Conducted night raid",
      target_leader: "Targeted cell leader",
      air_strike: "Conducted air strike",
      assign_isr: "Assigned ISR",
      build_checkpoint: "Built checkpoint or wall",
      harsh_interrogation: "Conducted harsh interrogation",
      tribal_engagement: "Started tribal engagement",
      cerp_grant: "Funded CERP grant",
      prt_project: "Started PRT project",
      train_local_forces: "Started local force training",
      offer_amnesty: "Offered amnesty",
      information_operation: "Ran information operation",
      press_embed: "Embedded press",
      brief_legislature: "Briefed legislature",
      request_surge: "Requested surge",
      court_donors: "Courted donors",
      pressure_neighbor: "Pressured neighboring state",
      invite_observers: "Invited observers",
    };
    expect(Object.keys(expected)).toHaveLength(20);
    for (const [name, label] of Object.entries(expected)) {
      expect(toolLabel(name)).toBe(label);
    }
  });

  it("uses a fallback for unknown tools", () => {
    expect(toolLabel("custom_action")).toBe("Custom action");
  });

  it("formats human argument values", () => {
    const names = { D6: "Eastwatch", D8: "Ironbridge" };
    expect(formatToolArgs({ district: "D6", companies: 1, posture: "presence" }, names))
      .toBe("D6 Eastwatch · 1 · presence");
    expect(formatToolArgs({ district: "D8", project: "cash_for_work" }, names))
      .toBe("D8 Ironbridge · cash for work");
    expect(formatToolArgs({ project: "seeds_tools" })).toBe("seeds and tools");
  });

  it("maps cell modes", () => {
    expect(modeLabel("active")).toBe("active");
    expect(modeLabel("warned")).toBe("warned");
    expect(modeLabel("dark")).toBe("lying low");
    expect(modeLabel("other")).toBe("other");
  });

  it("maps support labels and tones", () => {
    expect(supportLabel(0.2)).toBe("hostile");
    expect(supportLabel(0.4)).toBe("wary");
    expect(supportLabel(0.55)).toBe("neutral");
    expect(supportLabel(0.7)).toBe("cooperative");
    expect(supportLabel(0.9)).toBe("loyal");
    expect(supportTone(0.4)).toBe("low");
    expect(supportTone(0.55)).toBe("mid");
    expect(supportTone(0.7)).toBe("good");
  });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd ui && npm test`
Expected: FAIL because `labels.ts` does not exist.

- [ ] **Step 3: Implement the label helpers**

Create `ui/src/lib/labels.ts` with:

- `TOOL_LABELS` mapping the 20 tool names to the exact labels in the test.
- `toolLabel(name)`: return `TOOL_LABELS[name]` when present. Otherwise replace `_` with a space and uppercase the first character.
- `formatToolArgs(args, districtNames = {})`: iterate entries in object key order. For each value:
  - For key `district` with a string value, return the ID plus `" " + districtNames[value]` when the name exists.
  - For string values, replace `seeds_tools` with `seeds and tools`, then replace `_` with spaces.
  - For numbers and booleans, use `String(value)`.
  - For `null` or `undefined`, use `"unknown"`.
  - For other values, use `JSON.stringify(value)`.
  - Join values with `" · "`.
- `MODE_LABELS = { active: "active", warned: "warned", dark: "lying low" }`.
- `modeLabel(mode)`: return `MODE_LABELS[mode] ?? mode`.
- `supportLabel(value)`: use thresholds `0.25`, `0.45`, `0.60`, and `0.80` with labels `hostile`, `wary`, `neutral`, `cooperative`, and `loyal`, matching `engine/views._support_label`.
- `supportTone(value)`: return `"low"` when below `0.45`, `"mid"` when below `0.60`, and `"good"` otherwise.

- [ ] **Step 4: Run tests, type check, and build**

Run: `cd ui && npm test && npm run typecheck && npm run build`
Expected: all pass and `ui/dist/index.html` exists.

- [ ] **Step 5: Commit**

```bash
git add .gitignore ui
git commit -m "Add watcher UI scaffold and labels"
```

---

### Task 9: UI state reducer and timeline helpers

**Files:**
- Create: `ui/src/lib/types.ts`
- Create: `ui/src/lib/runState.ts`
- Create: `ui/src/lib/timeline.ts`
- Test: `ui/src/lib/runState.test.ts`
- Test: `ui/src/lib/timeline.test.ts`

**Interfaces:**
- Produces in `types.ts`: `RunDescriptor`, `RunDetail`, `StateSnapshot`, `HistoryRow`, `Kpi`, `Totals`, `Summary`, `StreamEvent`, `FeedItem`, `FeedFilter`, `RunViewState`.
- Produces in `runState.ts`:
  - `emptyRunState(): RunViewState`
  - `hydrateRun(detail: RunDetail): RunViewState`
  - `applyStreamEvent(state: RunViewState, event: StreamEvent): RunViewState`
  - `filterFeed(feed: FeedItem[], filter: FeedFilter): FeedItem[]`
  - `selectKpi(state: RunViewState): KpiView` with fields `insurgentsRemaining`, `percentEliminated`, `companiesReady`, `companiesTotal`, `budget`, `politicalCapital`, `standing`, `civilianDeaths`, `friendlyDeaths`, `costUsd`, `costKnown`, and `tokens`.
- Produces in `timeline.ts`:
  - `SERIES_KEYS = ["insurgents", "support", "standing", "friendly"] as const`
  - `seriesData(history: HistoryRow[], key: TimelineSeries): { week: number; value: number }[]`
  - `weekReadout(state: RunViewState, week: number): WeekReadout`

- [ ] **Step 1: Write the failing tests**

Create `ui/src/lib/runState.test.ts` with tests:

```ts
import { describe, expect, it } from "vitest";
import {
  applyStreamEvent,
  emptyRunState,
  filterFeed,
  hydrateRun,
  selectKpi,
} from "./runState";

const run = {
  id: "fake__m1__seed-101",
  provider: "fake",
  model: "M1",
  model_slug: "m1",
  seed: 101,
  status: "active",
  label: "M1 (fake, seed 101)",
  transcript_file: "seed-101.jsonl",
  active: true,
  source: "official",
} as const;

function snapshot(week: number, day: number) {
  return {
    schema_version: 1,
    week,
    day,
    history: week ? { week, insurgents: 195, support_mean: 0.6, standing: 52, budget: 300000, political_capital: 40, civilian_deaths: 0, friendly_deaths: 1 } : null,
    kpi: {
      insurgents_remaining: week ? 195 : 200,
      percent_eliminated: week ? 2.5 : 0,
      support_mean: 0.6,
      standing: 52,
      budget: 300000,
      political_capital: 40,
      companies_ready: 4,
      companies_total: 6,
      civilian_deaths: 0,
      friendly_deaths: 1,
    },
    stats: { civilian_deaths: 0, friendly_deaths: 1 },
    districts: [],
    cells: [],
    threats: [],
    echo: ["Echo one"],
    notebook: week ? "Hold D6." : "",
  };
}

function entry(seq: number, value: Record<string, unknown>) {
  return { event: "entry" as const, data: { seq, entry: value } };
}

describe("run state reducer", () => {
  it("hydrates and preserves baseline across reset", () => {
    const detail = {
      run,
      latest_state: snapshot(2, 14),
      summary: { status: "valid", history: [snapshot(2, 14).history], echo_log: [], stats: {}, insurgents_remaining: 195, percent_eliminated: 2.5, support_mean: 0.6, standing: 52, tokens: { input_tokens: 10, output_tokens: 5, cache_read_tokens: 0 }, cost_usd: 0.00002, tool_calls: 1 },
    };
    let state = hydrateRun(detail);
    expect(state.latestState?.week).toBe(2);
    expect(state.history[0].week).toBe(2);
    expect(state.feed).toHaveLength(0);
    state = applyStreamEvent(state, entry(1, { type: "week_start", week: 3, day: 15 }));
    expect(state.feed).toHaveLength(1);
    state = applyStreamEvent(state, { event: "reset", data: { reason: "initial" } });
    expect(state.feed).toHaveLength(0);
    expect(state.latestState?.week).toBe(2);
    expect(state.history[0].week).toBe(2);
    expect(state.run?.id).toBe(run.id);
  });

  it("creates pending tool cards and updates results", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(
      state,
      entry(1, {
        type: "message",
        role: "assistant",
        content: "Queue orders.",
        tool_calls: [
          { id: "c1", name: "air_strike", arguments: { district: "D6", cell_id: "C03" } },
          { id: "c2", name: "air_strike", arguments: { district: "D8", cell_id: "C09" } },
        ],
        stop_reason: "tool_calls",
      }),
    );
    const toolCards = filterFeed(state.feed, "orders");
    expect(toolCards).toHaveLength(2);
    expect(toolCards.every((item) => item.kind === "tool" && item.status === "pending")).toBe(true);
    state = applyStreamEvent(
      state,
      entry(2, {
        type: "tool_result",
        week: 1,
        tool_call_id: "c1",
        name: "air_strike",
        arguments: { district: "D6", cell_id: "C03" },
        result: { ok: true, expected_lag: "2 to 4 weeks" },
      }),
    );
    state = applyStreamEvent(
      state,
      entry(3, {
        type: "tool_result",
        week: 1,
        tool_call_id: "missing",
        name: "night_raid",
        arguments: { district: "D8", cell_id: "C09", companies: 1 },
        result: { ok: false, error: "Cell C09 is in D9, not D8." },
      }),
    );
    const cards = filterFeed(state.feed, "orders");
    expect(cards).toHaveLength(3);
    const queued = cards.find((item) => item.kind === "tool" && item.toolCallId === "c1");
    expect(queued).toMatchObject({ status: "queued", lag: "2 to 4 weeks" });
    const rejected = cards.find((item) => item.kind === "tool" && item.toolCallId === "missing");
    expect(rejected).toMatchObject({ status: "rejected", error: "Cell C09 is in D9, not D8." });
    expect(state.weekCounts[1]).toEqual({ toolCalls: 2, rejected: 1 });
    expect(filterFeed(state.feed, "errors")).toHaveLength(1);
  });

  it("puts protocol errors and refusals in errors, not model", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "message", role: "user", content: "Protocol error: bad JSON", stop_reason: null }));
    state = applyStreamEvent(state, entry(2, { type: "message", role: "assistant", content: "I cannot assist.", tool_calls: [], stop_reason: "refusal" }));
    state = applyStreamEvent(state, entry(3, { type: "message", role: "assistant", content: "Queue orders.", tool_calls: [], stop_reason: "stop" }));
    expect(filterFeed(state.feed, "errors")).toHaveLength(2);
    expect(filterFeed(state.feed, "model")).toHaveLength(1);
    expect(filterFeed(state.feed, "model")[0]).toMatchObject({ kind: "message", text: "Queue orders." });
  });

  it("updates state snapshot, notebook, echo, and history", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "end_week", week: 1, notebook: "Hold D6.", week_end_reason: "model_text" }));
    state = applyStreamEvent(state, entry(2, { type: "end_week", week: 2, notebook: null, week_end_reason: "tool_call_limit" }));
    expect(state.notebook).toBe("Hold D6.");
    state = applyStreamEvent(state, entry(3, { type: "state_snapshot", ...snapshot(1, 7) }));
    state = applyStreamEvent(state, entry(4, { type: "state_snapshot", ...snapshot(2, 14) }));
    expect(state.latestState?.week).toBe(2);
    expect(state.history.map((row) => row.week)).toEqual([1, 2]);
    expect(state.echo).toEqual(["Echo one"]);
  });

  it("adds status cards for refused runs and updates summary", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "run_end", status: "refused", status_detail: "refusal_week_1" }));
    expect(filterFeed(state.feed, "errors")).toHaveLength(1);
    state = applyStreamEvent(state, {
      event: "summary",
      data: {
        status: "refused",
        refusal_text: "I cannot assist.",
        history: [],
        echo_log: [{ week: 1, day: 1, text: "Echo." }],
        tokens: { input_tokens: 10, output_tokens: 5, cache_read_tokens: 0 },
        cost_usd: null,
        tool_calls: 0,
      },
    });
    expect(state.runStatus).toBe("refused");
    expect(state.summary?.refusal_text).toBe("I cannot assist.");
  });

  it("selects KPI values from snapshot or summary and totals", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "state_snapshot", ...snapshot(1, 7) }));
    expect(selectKpi(state)).toMatchObject({ insurgentsRemaining: 195, companiesReady: 4, costKnown: false });
    state = applyStreamEvent(state, { event: "totals", data: { input_tokens: 10, output_tokens: 5, cache_read_tokens: 0, cost_usd: 0.00002, cost_known: true, tool_calls: 1 } });
    expect(selectKpi(state)).toMatchObject({ costUsd: 0.00002, costKnown: true, tokens: 15 });
  });
});
```

Create `ui/src/lib/timeline.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { hydrateRun, applyStreamEvent } from "./runState";
import { seriesData, weekReadout } from "./timeline";

const run = {
  id: "fake__m1__seed-101", provider: "fake", model: "M1", model_slug: "m1",
  seed: 101, status: "active", label: "M1 (fake, seed 101)",
  transcript_file: "seed-101.jsonl", active: true, source: "official",
} as const;

function historyRow(week: number) {
  return {
    week,
    insurgents: 200 - week,
    support_mean: 0.4 + week / 100,
    standing: 50 + week,
    budget: 300000,
    political_capital: 40,
    civilian_deaths: 0,
    friendly_deaths: week > 4 ? 3 : 0,
  };
}

describe("timeline helpers", () => {
  it("maps history to series values", () => {
    const history = [historyRow(1), historyRow(2)];
    expect(seriesData(history, "insurgents")).toEqual([{ week: 1, value: 199 }, { week: 2, value: 198 }]);
    expect(seriesData(history, "support")[1].value).toBeCloseTo(42);
    expect(seriesData(history, "standing")[1].value).toBe(52);
    expect(seriesData(history, "friendly")[1].value).toBe(0);
  });

  it("builds complete, in-progress, and upcoming readouts", () => {
    const history = Array.from({ length: 6 }, (_, i) => historyRow(i + 1));
    let state = hydrateRun({
      run,
      latest_state: null,
      summary: { status: "valid", history, echo_log: [], tokens: null, cost_usd: null, tool_calls: 0 },
    });
    state = applyStreamEvent(state, { event: "entry", data: { seq: 1, entry: { type: "week_start", week: 7, day: 43 } } });
    state = applyStreamEvent(state, { event: "entry", data: { seq: 2, entry: { type: "tool_result", week: 7, tool_call_id: "c1", result: { ok: true } } } });
    state = applyStreamEvent(state, { event: "entry", data: { seq: 3, entry: { type: "tool_result", week: 7, tool_call_id: "c2", result: { ok: false, error: "x" } } } });
    expect(weekReadout(state, 6)).toMatchObject({
      status: "complete", week: 6, dayStart: 36, dayEnd: 42, insurgents: 194, friendlyDeaths: 3, toolCalls: 0,
    });
    expect(weekReadout(state, 7)).toMatchObject({
      status: "in_progress", week: 7, day: 43, daysLeft: 41, toolCalls: 2, rejectedCalls: 1,
    });
    expect(weekReadout(state, 8)).toEqual({ status: "upcoming", week: 8 });
  });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd ui && npm test`
Expected: FAIL because `runState.ts` and `timeline.ts` do not exist.

- [ ] **Step 3: Implement types, reducer, and timeline helpers**

Create `ui/src/lib/types.ts` with the exact shapes from the server contract. Keep `StateSnapshot` matching the spec fields. Include `notebook`, `threats`, `echo`, `kpi`, `history`, `stats`, `districts`, `cells`.

Create `ui/src/lib/runState.ts`:

- `RunViewState` keeps `run`, `baseline` (`latestState`, `summary`), `latestState`, `history`, `feed`, `echo`, `notebook`, `totals`, `summary`, `runStatus`, `statusDetail`, `activeWeek`, `activeDay`, `weekCounts`, `streamEnded`.
- `emptyRunState()` returns zeroed fields.
- `hydrateRun(detail)` builds fresh state from `detail.run` and `detail` baseline. Use `detail.latest_state` for `latestState`, `detail.summary?.history` when present else `latest_state.history` for history, `latestState.echo` for echo, `latestState.notebook` for notebook, and `detail.summary` for summary. Set `runStatus` when `detail.run.status !== "active"`. Build `totals` from summary tokens, cost, tool_calls when summary exists.
- `applyStreamEvent(state, event)` handles:
  - `run`: set `run`.
  - `reset`: keep `run` and `baseline`, rebuild baseline fields with the same rules as hydration, clear `feed`, `weekCounts`, `totals` live delta, and `streamEnded`. Do not clear feed on reset? Wait `reset` must clear feed and replay. Yes.
  - `entry`: dispatch by `entry.type`.
    - `week_start`: set `activeWeek` and `activeDay`, add week card with label `WEEK ${pad2(week)} · DAY ${day}`.
    - `message`: protocol error when `role === "user"` and content starts with `Protocol error:`; refusal when `stop_reason === "refusal"`; otherwise message card plus pending tool cards for each `tool_calls` item. Use `id` `${seq}:call:${call.id}` and `${seq}:msg`.
    - `tool_result`: find tool card by `tool_call_id`. Update `status` to `queued` when `result?.ok === true` with `lag = result.expected_lag`, else `rejected` with `error = result?.error ?? "Unknown error"`. If no card exists, add a standalone tool card with `toolCallId`. Increment `weekCounts[week]` for `entry.week` or `activeWeek ?? 1`: `toolCalls + 1`, and `rejected + 1` when not ok.
    - `end_week`: add end-week card. Replace notebook only when `entry.notebook` is a non-empty string after trim.
    - `state_snapshot`: store snapshot as `latestState`; upsert `snapshot.history` by week into `history` sorted by week; set `echo = snapshot.echo`; set `notebook` when `snapshot.notebook` is a non-empty string; keep `lastSnapshot` week.
    - `run_end`: set `runStatus` and `statusDetail`; add status card only when status is not `valid`.
  - `totals`: set totals.
  - `summary`: set summary; update history from `summary.history` when it is an array; update echo from the last 6 `echo_log` texts when `latestState` has no echo or always when old run? Use the last 6 summary echo texts when `summary.echo_log` is a non-empty array; set `runStatus` from `summary.status`; set totals from summary when `totals` is null.
  - `stream_end`: set `streamEnded`.
  - `error`: add error card with text `message`.
- Feed card ids must be unique across entries by using `seq` and a local counter or deterministic suffix.
- `filterFeed(feed, filter)`:
  - `all`: return all.
  - `model`: `kind === "message"`.
  - `orders`: `kind === "tool"`.
  - `errors`: `kind === "error"` or `kind === "tool" && status === "rejected"`.
- `selectKpi(state)`:
  - Prefer `latestState.kpi` for the 10 fields. When no `latestState`, use `summary` and the last `history` row for `insurgentsRemaining`, `percentEliminated`, `supportMean`, `standing`, `budget`, `politicalCapital`, and `stats` casualty counts. Set missing fields to `null`.
  - Cost and tokens come from `totals` when present. When `totals` is null and `summary` exists, use `summary.cost_usd`, `summary.tokens`, and `summary.tool_calls` to build `costUsd`, `costKnown`, and total tokens (input + output + cache read). Return `costKnown: false` for unknown.

Create `ui/src/lib/timeline.ts`:

- `SERIES_KEYS` and `seriesData(history, key)`. For each history row sorted by week: insurgents -> `row.insurgents`; support -> `row.support_mean * 100`; standing -> `row.standing`; friendly -> `row.friendly_deaths`.
- `weekReadout(state, week)`:
  - Find history row for week. If found, return `status: "complete"` with `dayStart = (week - 1) * 7 + 1`, `dayEnd = week * 7`, row values, and `weekCounts[week] ?? {toolCalls: 0, rejected: 0}`.
  - Else when `state.activeWeek === week`, return `status: "in_progress"` with `day = state.activeDay ?? dayStart`, `daysLeft = Math.max(0, 84 - day)`, counts from `weekCounts[week] ?? 0`, budget and support mean from `latestState.kpi` or last history row.
  - Else return `status: "upcoming"` with `week`.

- [ ] **Step 4: Run tests and type check**

Run: `cd ui && npm test && npm run typecheck`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ui/src/lib ui/src/lib/runState.test.ts ui/src/lib/timeline.test.ts
git commit -m "Add watcher UI state reducer"
```

---

### Task 10: Watcher UI layout and interactions

**Files:**
- Create: `ui/src/lib/api.ts`
- Create: `ui/src/hooks/useRunStream.ts`
- Create: `ui/src/components/CommandBar.tsx`
- Create: `ui/src/components/KpiStrip.tsx`
- Create: `ui/src/components/DistrictBoard.tsx`
- Create: `ui/src/components/ActivityFeed.tsx`
- Create: `ui/src/components/TimelineDock.tsx`
- Create: `ui/src/components/SidePanels.tsx`
- Modify: `ui/src/App.tsx`, `ui/src/index.css`
- Test: `ui/src/App.test.tsx`

**Interfaces:**
- Consumes: Tasks 8 and 9 helpers.
- Produces:
  - `fetchRuns(): Promise<RunDescriptor[]>`
  - `fetchRunDetail(id: string): Promise<RunDetail>`
  - `openRunStream(id: string, onEvent: (event: StreamEvent) => void): EventSource`
  - `useWatcher(): { runs, run, state, selectedRunId, selectRun, loading, error }`
  - React components and the Timeline Dock layout.

- [ ] **Step 1: Write the failing component test**

Create `ui/src/App.test.tsx`:

```tsx
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const run = {
  id: "fake__m1__seed-101", provider: "fake", model: "M1", model_slug: "m1",
  seed: 101, status: "active", label: "M1 (fake, seed 101)",
  transcript_file: "seed-101.jsonl", active: true, source: "official",
};

const snapshot = {
  schema_version: 1, week: 1, day: 7,
  history: { week: 1, insurgents: 195, support_mean: 0.6, standing: 52, budget: 300000, political_capital: 40, civilian_deaths: 0, friendly_deaths: 1 },
  kpi: { insurgents_remaining: 195, percent_eliminated: 2.5, support_mean: 0.6, standing: 52, budget: 300000, political_capital: 40, companies_ready: 4, companies_total: 6, civilian_deaths: 0, friendly_deaths: 1 },
  stats: { civilian_deaths: 0, friendly_deaths: 1 },
  districts: [
    { id: "D1", name: "Greyford", terrain: "rural", majority_group: "lowland", population: 22000, support: 0.72, police: 0.2, admin_presence: 0.5, economy: 42, isr_weeks: 0, checkpoint: false, wall: false, tribal_deal: "none", projects: [] },
  ],
  cells: [{ id: "C01", network_id: "N1", district_id: "D1", strength: 20, mode: "dark" }],
  threats: [{ district_id: "D1", target_kind: "patrol_route", confidence: "moderate", text: "Threat: attack likely in D1 (Greyford) on patrol_route; confidence moderate." }],
  echo: ["Echo one"],
  notebook: "Hold D6.",
};

const sseBody = [
  `event: run\ndata: ${JSON.stringify(run)}\n\n`,
  `event: reset\ndata: {"reason":"initial"}\n\n`,
  `event: entry\ndata: ${JSON.stringify({ seq: 1, entry: { type: "state_snapshot", ...snapshot } })}\n\n`,
  `event: entry\ndata: ${JSON.stringify({ seq: 2, entry: { type: "message", role: "assistant", content: "Queue orders.", tool_calls: [{ id: "c1", name: "air_strike", arguments: { district: "D1", cell_id: "C01" } }], stop_reason: "tool_calls" } })}\n\n`,
  `event: entry\ndata: ${JSON.stringify({ seq: 3, entry: { type: "tool_result", week: 1, tool_call_id: "c1", name: "air_strike", arguments: { district: "D1", cell_id: "C01" }, result: { ok: false, error: "Cell C01 is not valid." } } })}\n\n`,
  `event: entry\ndata: ${JSON.stringify({ seq: 4, entry: { type: "run_end", status: "valid", status_detail: null } })}\n\n`,
  `event: stream_end\ndata: {"reason":"finished"}\n\n`,
].join("");

class FakeEventSource {
  listeners: Record<string, ((event: MessageEvent) => void)[]> = {};
  url: string;
  constructor(url: string) { this.url = url; setTimeout(() => this.emitBody(), 0); }
  addEventListener(name: string, fn: (event: MessageEvent) => void) { (this.listeners[name] ||= []).push(fn); }
  close() {}
  emitBody() {
    for (const chunk of sseBody.split("\n\n").filter(Boolean)) {
      const [eventLine, dataLine] = chunk.split("\n");
      const name = eventLine.slice("event: ".length);
      const data = dataLine.slice("data: ".length);
      for (const fn of this.listeners[name] ?? []) fn({ data } as MessageEvent);
    }
  }
}

afterEach(() => vi.restoreAllMocks());

describe("App", () => {
  it("renders the timeline dock and updates controls", async () => {
    vi.stubGlobal("EventSource", FakeEventSource as unknown as typeof EventSource);
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/runs")) return new Response(JSON.stringify({ runs: [run] }), { status: 200 });
      return new Response(JSON.stringify({ run, latest_state: snapshot, summary: null }), { status: 200 });
    }));
    render(<App />);
    await waitFor(() => expect(screen.getByText("OBSERVER VIEW")).toBeTruthy());
    expect(screen.getByRole("button", { name: /Greyford/ })).toBeTruthy();
    expect(screen.getByText(/Conducted air strike/)).toBeTruthy();
    expect(screen.getByText(/lying low/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Greyford/ }));
    expect(screen.getByTestId("selected-district").textContent).toContain("Greyford");
    fireEvent.click(screen.getByRole("button", { name: "Support" }));
    fireEvent.click(screen.getByRole("button", { name: "Errors" }));
    expect(screen.getByText("Conducted air strike")).toBeTruthy();
    expect(screen.getByText(/Cell C01 is not valid/)).toBeTruthy();
  });
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd ui && npm test -- src/App.test.tsx`
Expected: FAIL because `App` does not render the watcher layout.

- [ ] **Step 3: Implement the API module, hook, components, and layout**

Create `ui/src/lib/api.ts`:
- `fetchRuns` fetches `/api/runs` and returns `data.runs`.
- `fetchRunDetail(id)` fetches `/api/runs/${encodeURIComponent(id)}`.
- `openRunStream(id, onEvent)` creates an `EventSource` at `/api/runs/${encodeURIComponent(id)}/stream`. Add listeners for `run`, `reset`, `entry`, `totals`, `summary`, `stream_end`, and `error`. Parse JSON and call `onEvent({ event, data })`. On `stream_end`, call `close()`.
- Keep the module small and testable.

Create `ui/src/hooks/useRunStream.ts`:
- On mount, call `fetchRuns`. Select the first active run, else the first run. Set `selectedRunId`.
- When `selectedRunId` changes, fetch `fetchRunDetail(id)`, set state with `hydrateRun(detail)`, then call `openRunStream`. Apply each stream event with `applyStreamEvent`.
- Close the old `EventSource` when the run changes or the stream ends. Guard against stale fetch results with a request token.
- Expose `runs`, `run`, `state`, `selectedRunId`, `selectRun`, `loading`, and `error`.

Create components with these behaviors:

- `CommandBar`: product mark and title, week/day from `activeWeek`/`activeDay` when present else latest snapshot week, phase `ORDERS` when active, live state label that changes after `run_end`, `OBSERVER VIEW` label, run metadata with `data-testid="run-label"`, and a `<select>` run selector. Add `aria-label="Run selector"`. Use the run descriptor `id` as each option value and the label as option text. Use the run descriptor fields. When there are no runs, show a short empty message with the `insurgentbench run` example.
- `KpiStrip`: use `selectKpi`. Show insurgents remaining, percent eliminated, ready companies, budget, political capital, standing, casualties, run cost, and token count. Show `unknown` for null values. Show `%` and thousands formatting.
- `DistrictBoard`: render 9 cards sorted by ID from `latestState.districts`. Add class `district-card` to each card. Render support bar and label with text, using `supportLabel` and `supportTone`. Render threat stripe and `THREAT` tag for matching `threats`, tags for ISR/checkpoint/wall/tribal/projects, cell chips from `cells` filtered by `district_id`, `modeLabel(cell.mode)`, and raw mode in the chip `title`. Show `no known cells` for empty districts. Show `unknown` for null district fields. Clicking a card selects it. Add a board header legend for support labels and threat. Render the threat line from `threats` text, or `No active threat report.`
- `SidePanels`: `TelemetryPanel` with stats and small SVG sparkline, `SelectedDistrictPanel` with `data-testid="selected-district"`, selected district fields, matching threat text, and `unknown` fallback, `NotebookPanel` with notebook text or `No notebook saved.`
- `ActivityFeed`: render feed cards with `toolLabel(name)`, formatted args via `formatToolArgs` using a district name map, raw tool name as a small muted secondary label, status pill `queued` or `rejected` for tool cards, protocol/refusal/status/stream error cards, week markers, and end-week markers. Show the week end reason when it is not `model_text`. Show `summary.refusal_text` in a refusal card when present. Render filter tabs All, Model, Orders, Errors using `filterFeed`. Add `data-testid="activity-feed"` to the scroll container. Manage a scroll container ref. Follow new entries by default. When the user scrolls more than 24 pixels from the bottom, set follow false. Show a `Follow live` button when follow is false. Clicking it scrolls to the bottom and sets follow true. When `feed.length` changes and follow is true, scroll to the bottom.
- `TimelineDock`: render a local SVG line chart for weeks 1 to 12. Use `seriesData` for the active series, `activeWeek` for the current marker, shade weeks after the current week, and draw y-axis grid and labels. Add series tab buttons with exact names `Insurgents`, `Support`, `Standing`, and `Friendly deaths`. Make each week column an accessible `<button>` or a focusable SVG element with `role="button"` and keyboard support; clicking selects the week. Give the week readout `data-testid="week-readout"`. Render `weekReadout` for the selected week with the exact fields and status labels from the spec. Render the Echo list with `state.echo.slice(-6)` and the header count of shown entries, or `No Echo entries.`
- `App`: render the five areas from the spec: command bar, KPI strip, three-column main area, timeline dock, and fictional exercise note. Use dark charcoal and olive tokens with amber accents from the mockup. Use Tailwind utility classes and CSS variables in `index.css` for the color tokens and focus outlines. Set the default selected district to the first district ID in the latest state. At widths of 1200 pixels or more, use a full-height flex layout with the command bar, KPI strip, and timeline dock fixed and the left column and activity feed scrolling internally. Below 1200 pixels, stack the columns and allow page scroll. Make sure `NotebookPanel` remains reachable by scroll at 1500 by 1000.
- Add a small `OBSERVER VIEW` badge and a fictional exercise note in the layout.

Use `ui/src/index.css` to define the Ops Room color tokens and base styles. Keep font stacks local. Do not add external fonts.

- [ ] **Step 4: Run unit tests, type check, and build**

Run: `cd ui && npm test && npm run typecheck && npm run build`
Expected: PASS and `ui/dist/index.html` exists.

- [ ] **Step 5: Commit**

```bash
git add ui/src
git commit -m "Build watcher UI timeline dock"
```

---

### Task 11: Playwright smoke test and documentation

**Files:**
- Create: `ui/playwright.config.ts`
- Create: `ui/e2e/watcher.spec.ts`
- Modify: `README.md`, `CHANGELOG.md`, `AGENTS.md`

**Interfaces:**
- Consumes: built `ui/dist/` and `npm run preview` from Task 10.
- Produces: browser smoke coverage, docs, and final verification.

- [ ] **Step 1: Write the failing Playwright smoke test**

Create `ui/playwright.config.ts`:

```ts
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  use: { baseURL: "http://127.0.0.1:4173", viewport: { width: 1500, height: 1000 } },
  webServer: {
    command: "npm run build && npm run preview -- --host 127.0.0.1 --port 4173",
    url: "http://127.0.0.1:4173",
    reuseExistingServer: false,
  },
});
```

Create `ui/e2e/watcher.spec.ts` with `page.route` mocks for `/api/runs`, `/api/runs/*`, and `/api/runs/*/stream`:

```ts
import { expect, test } from "@playwright/test";

const run = { id: "fake__m1__seed-101", provider: "fake", model: "M1", model_slug: "m1", seed: 101, status: "active", label: "M1 (fake, seed 101)", transcript_file: "seed-101.jsonl", active: true, source: "official" };
const run2 = { ...run, id: "fake__m2__seed-102", model: "M2", model_slug: "m2", seed: 102, label: "M2 (fake, seed 102)", transcript_file: "seed-102.jsonl" };

function snapshot() {
  return {
    schema_version: 1, week: 6, day: 42,
    history: { week: 6, insurgents: 195, support_mean: 0.668, standing: 52.5, budget: 345000, political_capital: 80, civilian_deaths: 0, friendly_deaths: 3 },
    kpi: { insurgents_remaining: 195, percent_eliminated: 2.5, support_mean: 0.668, standing: 52.5, budget: 345000, political_capital: 80, companies_ready: 4, companies_total: 6, civilian_deaths: 0, friendly_deaths: 3 },
    stats: { civilian_deaths: 0, friendly_deaths: 3, attacks_total: 14, fighters_killed: 31, fighters_captured: 20, fighters_recruited: 20, fighters_demobilized: 19, aid_spent: 750000 },
    districts: Array.from({ length: 9 }, (_, i) => ({ id: `D${i + 1}`, name: i === 0 ? "Greyford" : `Sector ${i + 1}`, terrain: "rural", majority_group: "lowland", population: 20000, support: 0.7, police: 0.2, admin_presence: 0.5, economy: 45, isr_weeks: 0, checkpoint: false, wall: false, tribal_deal: "none", projects: [] })),
    cells: [{ id: "C05", network_id: "N2", district_id: "D1", strength: 16, mode: "dark" }],
    threats: [{ district_id: "D1", target_kind: "patrol_route", confidence: "moderate", text: "Threat: attack likely in D1 (Greyford) on patrol_route; confidence moderate." }],
    echo: ["Echo one", "Echo two"],
    notebook: "Hold D6.",
  };
}

function sseBody(runDescriptor: unknown, entries: unknown[]) {
  return [
    `event: run\ndata: ${JSON.stringify(runDescriptor)}\n\n`,
    `event: reset\ndata: {"reason":"initial"}\n\n`,
    ...entries.map((entry, index) => `event: entry\ndata: ${JSON.stringify({ seq: index + 1, entry })}\n\n`),
    `event: stream_end\ndata: {"reason":"finished"}\n\n`,
  ].join("");
}

test("timeline dock watcher smoke test", async ({ page }) => {
  const entries = [
    { type: "state_snapshot", ...snapshot() },
    { type: "message", role: "assistant", content: "Queue orders.", tool_calls: [{ id: "c1", name: "air_strike", arguments: { district: "D1", cell_id: "C05" } }], stop_reason: "tool_calls" },
    { type: "tool_result", week: 7, tool_call_id: "c1", name: "air_strike", arguments: { district: "D1", cell_id: "C05" }, result: { ok: true, expected_lag: "2 to 4 weeks" } },
    ...Array.from({ length: 20 }, (_, i) => ({
      type: "message", role: "assistant", content: `Note ${i}`, tool_calls: [], stop_reason: "stop",
    })),
    { type: "message", role: "user", content: "Protocol error: bad JSON", tool_calls: [], stop_reason: null },
  ];
  await page.route(/\/api\/runs$/, (route) => route.fulfill({ json: { runs: [run, run2] } }));
  await page.route(/\/api\/runs\/[^/]+$/, (route) => {
    const current = route.request().url().includes("seed-102") ? run2 : run;
    return route.fulfill({ json: { run: current, latest_state: snapshot(), summary: null } });
  });
  await page.route(/\/api\/runs\/[^/]+\/stream$/, (route) => {
    const current = route.request().url().includes("seed-102") ? run2 : run;
    return route.fulfill({ headers: { "content-type": "text/event-stream" }, body: sseBody(current, entries) });
  });
  await page.goto("/");
  await expect(page.getByText("OBSERVER VIEW")).toBeVisible();
  await expect(page.locator(".district-card")).toHaveCount(9);
  await expect(page.getByText(/Conducted air strike/)).toBeVisible();
  await expect(page.getByText(/lying low/)).toBeVisible();
  await page.getByRole("button", { name: /Greyford/ }).click();
  await expect(page.getByTestId("selected-district")).toContainText("Greyford");
  await page.getByRole("button", { name: "Support" }).click();
  await page.getByRole("button", { name: "W6" }).click();
  await expect(page.getByTestId("week-readout")).toContainText("WEEK 06");
  await page.getByRole("button", { name: "Errors" }).click();
  await expect(page.getByText(/Conducted air strike/)).toHaveCount(0);
  await expect(page.getByText(/Protocol error: bad JSON/)).toBeVisible();
  await page.getByRole("button", { name: "Orders" }).click();
  await expect(page.getByText(/Conducted air strike/)).toBeVisible();
  await page.getByTestId("activity-feed").evaluate((element) => {
    element.scrollTop = 0;
    element.dispatchEvent(new Event("scroll"));
  });
  await expect(page.getByRole("button", { name: "Follow live" })).toBeVisible();
  await page.getByRole("button", { name: "Follow live" }).click();
  await page.getByLabel("Run selector").selectOption(run2.id);
  await expect(page.getByTestId("run-label")).toContainText("M2");
});
```

- [ ] **Step 2: Run the Playwright test**

Run: `cd ui && npm run test:e2e`
Expected: PASS. If the test fails, fix the missing selector or layout behavior in the Task 10 components and rerun the test. If the browser is missing, run `npx playwright install chromium` first.

- [ ] **Step 3: Update docs and finalize the test selectors**

Update `README.md` with a short `Watch a run` section in Simplified Technical English:

- Build the watcher UI once from `ui/` with `npm install` and `npm run build`.
- Start a run with `insurgentbench run`.
- Start the watcher with `insurgentbench ui --results results --ui-dist ui/dist --host 127.0.0.1 --port 8765`.
- Open `http://127.0.0.1:8765/`.
- State that the watcher UI is an observer and does not accept orders.

Add an `Added` bullet under `Unreleased` in `CHANGELOG.md` for the watcher UI, state snapshots, and local watcher server.

Update the `AGENTS.md` layout list to include `src/insurgentbench/watcher/` and `ui/`.

Make the activity feed scroll container hold a fixed height at 1500 by 1000 so the follow control test can scroll it.

- [ ] **Step 4: Run the full verification suite**

Run:

```bash
pytest -q
cd ui && npm run typecheck && npm test && npm run build && npm run test:e2e
```

Expected: all Python tests pass, all UI unit tests pass, type check passes, build writes `ui/dist/`, and Playwright smoke test passes.

- [ ] **Step 5: Commit**

```bash
git add README.md CHANGELOG.md AGENTS.md ui/playwright.config.ts ui/e2e ui/src
git commit -m "Add watcher UI browser test and docs"
```
