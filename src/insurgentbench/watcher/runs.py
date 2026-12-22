import json
import re
from dataclasses import dataclass
from pathlib import Path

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
        summary = load_summary(path.with_suffix(".json"))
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
                summary_path=path.with_suffix(".json"),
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
