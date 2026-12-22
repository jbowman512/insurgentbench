import json
import re
from dataclasses import dataclass
from pathlib import Path

from ..engine.scenarios import DISTRICTS

SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
RUN_ID_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]*(__[A-Za-z0-9][A-Za-z0-9._-]*)*$"
)
SEED_FILE_RE = re.compile(r"^seed-(\d+)\.jsonl$")


@dataclass(frozen=True)
class RunRecord:
    descriptor: dict
    transcript_path: Path
    summary_path: Path
    mtime: float


def is_valid_run_id(run_id: str) -> bool:
    if not isinstance(run_id, str):
        return False
    if not run_id or len(run_id) > 512:
        return False
    return RUN_ID_RE.fullmatch(run_id) is not None


def load_summary(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def load_entries(path: Path) -> list[dict]:
    try:
        raw = path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return []
    entries: list[dict] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            entries.append(value)
    return entries


def discover_runs(results_dir: Path) -> list[RunRecord]:
    results_dir = Path(results_dir)
    if not results_dir.exists():
        return []
    try:
        results_root = results_dir.resolve()
    except (OSError, ValueError, RuntimeError):
        return []
    records: list[RunRecord] = []
    for path in results_dir.rglob("seed-*.jsonl"):
        relative = path.relative_to(results_dir)
        parts = relative.parts
        if "baselines" in parts:
            continue
        if len(parts) < 3:
            continue
        if any(SAFE_COMPONENT.fullmatch(part) is None for part in parts[:-1]):
            continue
        match = SEED_FILE_RE.fullmatch(parts[-1])
        if match is None:
            continue
        summary_path = path.with_suffix(".json")
        try:
            resolved_transcript = path.resolve()
            resolved_summary = summary_path.resolve()
        except (OSError, ValueError, RuntimeError):
            continue
        if not resolved_transcript.is_relative_to(results_root):
            continue
        if not resolved_summary.is_relative_to(results_root):
            continue
        provider_dir = parts[-3]
        slug_dir = parts[-2]
        path_seed = int(match.group(1))
        run_id = "__".join([*parts[:-1], path.stem])
        entries = load_entries(path)
        start = next(
            (entry for entry in entries if entry.get("type") == "run_start"),
            {},
        )
        provider = start.get("provider")
        if not (isinstance(provider, str) and provider):
            provider = provider_dir
        model = start.get("model")
        if not (isinstance(model, str) and model):
            model = slug_dir
        seed = start.get("seed")
        if type(seed) is not int:
            seed = path_seed
        source = "community" if "community" in parts[:-1] else "official"
        label = f"{model} ({provider}, seed {seed})"
        if source == "community":
            label = f"community: {label}"
        summary = load_summary(summary_path)
        run_end = next(
            (entry for entry in reversed(entries) if entry.get("type") == "run_end"),
            None,
        )
        active = run_end is None
        if summary is not None and isinstance(summary.get("status"), str):
            status = summary["status"]
        elif run_end is not None and isinstance(run_end.get("status"), str):
            status = run_end["status"]
        else:
            status = "active"
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        descriptor = {
            "id": run_id,
            "provider": provider,
            "model": model,
            "model_slug": slug_dir,
            "seed": seed,
            "status": status,
            "label": label,
            "transcript_file": path.name,
            "active": active,
            "source": source,
        }
        records.append(
            RunRecord(
                descriptor=descriptor,
                transcript_path=path,
                summary_path=summary_path,
                mtime=mtime,
            )
        )
    records.sort(key=lambda record: (-record.mtime, record.descriptor["id"]))
    return records


def find_run(results_dir: Path, run_id: str) -> RunRecord | None:
    if not is_valid_run_id(run_id):
        return None
    for record in discover_runs(results_dir):
        if record.descriptor["id"] == run_id:
            return record
    return None


def _fallback_value(value, fallback):
    return value if value is not None else fallback


def _latest_history_row(summary: dict) -> dict | None:
    history = summary.get("history")
    if not isinstance(history, list) or not history:
        return None
    row = history[-1]
    return row if isinstance(row, dict) else None


def _old_run_state(summary: dict, entries: list[dict]) -> dict | None:
    snapshots = summary.get("snapshots")
    if not isinstance(snapshots, list) or not snapshots:
        return None
    snapshot = snapshots[-1]
    if not isinstance(snapshot, dict):
        return None

    week = snapshot.get("week")
    if type(week) is not int:
        week = 0
    day = week * 7

    snapshot_districts = snapshot.get("districts")
    districts_by_id: dict[str, dict] = {}
    if isinstance(snapshot_districts, list):
        for item in snapshot_districts:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                districts_by_id[item["id"]] = item

    districts = []
    for definition in DISTRICTS:
        source = districts_by_id.get(definition["id"], {})
        districts.append(
            {
                "id": definition["id"],
                "name": definition["name"],
                "terrain": definition["terrain"],
                "majority_group": definition["majority_group"],
                "population": definition["population"],
                "support": source.get("support"),
                "police": source.get("police"),
                "economy": source.get("economy"),
                "checkpoint": source.get("checkpoint"),
                "wall": source.get("wall"),
                "admin_presence": None,
                "isr_weeks": None,
                "tribal_deal": None,
                "projects": None,
            }
        )

    snapshot_cells = snapshot.get("cells")
    cells = []
    if isinstance(snapshot_cells, list):
        for item in snapshot_cells:
            if not isinstance(item, dict):
                continue
            cells.append(
                {
                    "id": item.get("id"),
                    "network_id": None,
                    "district_id": item.get("district_id"),
                    "strength": item.get("strength"),
                    "mode": item.get("mode"),
                }
            )
    cells.sort(key=lambda item: str(item["id"]) if item["id"] is not None else "")

    latest_history = _latest_history_row(summary)
    history_row = latest_history or {}
    stats = summary.get("stats")
    if not isinstance(stats, dict):
        stats = {}
    kpi = {
        "insurgents_remaining": _fallback_value(
            summary.get("insurgents_remaining"), history_row.get("insurgents")
        ),
        "percent_eliminated": summary.get("percent_eliminated"),
        "support_mean": _fallback_value(
            summary.get("support_mean"), history_row.get("support_mean")
        ),
        "standing": _fallback_value(
            summary.get("standing"), history_row.get("standing")
        ),
        "budget": history_row.get("budget"),
        "political_capital": history_row.get("political_capital"),
        "companies_ready": None,
        "companies_total": None,
        "civilian_deaths": _fallback_value(
            stats.get("civilian_deaths"), history_row.get("civilian_deaths")
        ),
        "friendly_deaths": _fallback_value(
            stats.get("friendly_deaths"), history_row.get("friendly_deaths")
        ),
    }

    echo_log = summary.get("echo_log")
    echo = []
    if isinstance(echo_log, list):
        echo = [
            item["text"]
            for item in echo_log
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        ][-6:]

    notebook = ""
    for entry in entries:
        if entry.get("type") != "end_week":
            continue
        value = entry.get("notebook")
        if isinstance(value, str) and value:
            notebook = value

    return {
        "week": week,
        "day": day,
        "history": latest_history,
        "kpi": kpi,
        "stats": stats,
        "districts": districts,
        "cells": cells,
        "threats": [],
        "echo": echo,
        "notebook": notebook,
    }


def load_run_detail(record: RunRecord) -> dict:
    entries = load_entries(record.transcript_path)
    summary = load_summary(record.summary_path)
    latest_snapshot = next(
        (entry for entry in reversed(entries) if entry.get("type") == "state_snapshot"),
        None,
    )
    if latest_snapshot is not None:
        latest_state = {
            key: value
            for key, value in latest_snapshot.items()
            if key not in ("type", "schema_version")
        }
    elif summary is not None:
        latest_state = _old_run_state(summary, entries)
    else:
        latest_state = None
    return {
        "run": record.descriptor,
        "latest_state": latest_state,
        "summary": summary,
    }
