import json
import re
import shutil
import statistics
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from insurgentbench.agents.prompts import _TOOL_COST_TEXT
from insurgentbench.engine.config import OFFICIAL_SEEDS, STARTING_FIGHTERS
from insurgentbench.engine.tools import tool_schemas

_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SAFE_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _safe_component(value) -> bool:
    return (
        isinstance(value, str)
        and value not in (".", "..")
        and bool(_SAFE_COMPONENT.match(value))
    )


def _safe_filename(value) -> bool:
    return (
        isinstance(value, str)
        and value not in (".", "..")
        and "/" not in value
        and "\\" not in value
        and bool(_SAFE_FILENAME.match(value))
    )


def load_results(results_dir: Path) -> list[dict]:
    results_dir = Path(results_dir)
    if not results_dir.exists():
        return []
    rows: list[dict] = []
    for path in sorted(results_dir.rglob("seed-*.json")):
        relative = path.relative_to(results_dir)
        parts = relative.parts
        if not parts or parts[0] == "baselines":
            continue
        if len(parts) < 3:
            continue
        provider_dir, slug_dir, filename = parts[-3], parts[-2], parts[-1]
        if not _safe_component(provider_dir) or not _safe_component(slug_dir):
            continue
        match = re.fullmatch(r"seed-(\d+)\.json", filename)
        if not match:
            continue
        path_seed = int(match.group(1))
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        if data.get("provider") != provider_dir or data.get("model_slug") != slug_dir:
            continue
        if type(data.get("seed")) is not int or data.get("seed") != path_seed:
            continue
        transcript = data.get("transcript_file") or f"seed-{path_seed}.jsonl"
        if not _safe_filename(transcript):
            continue
        data = dict(data)
        data["transcript_file"] = transcript
        source = (
            "community"
            if "community" in parts[:-1] or data.get("source") == "community"
            else "official"
        )
        data["_source"] = source
        rows.append(data)
    return rows


def aggregate(rows: list[dict]) -> list[dict]:
    groups: dict[tuple[str, str, str], list[dict]] = {}
    for row in rows:
        source = row.get("_source", "official")
        key = (source, str(row.get("provider", "")), str(row.get("model_slug", "")))
        groups.setdefault(key, []).append(row)
    result = []
    for (source, provider, model_slug), group in sorted(groups.items()):
        if source == "official":
            eligible = [row for row in group if row.get("seed") in OFFICIAL_SEEDS]
        else:
            eligible = list(group)
        if not eligible:
            continue
        valid = [
            row
            for row in eligible
            if row.get("status") == "valid"
            and row.get("insurgents_remaining") is not None
        ]
        failed = [row for row in eligible if row.get("status") == "failed"]
        scored: list[tuple[int, float]] = []
        for row in eligible:
            status = row.get("status")
            kpi = row.get("insurgents_remaining")
            if status not in ("valid", "failed") or kpi is None:
                continue
            scored.append((0 if status == "valid" else 1, kpi))
        scored.sort(key=lambda pair: (pair[0], pair[1]))
        median_kpi = None
        median_failed = False
        if scored:
            middle = len(scored) // 2
            if len(scored) % 2 == 1:
                failed_rank, median_kpi = scored[middle]
                median_failed = failed_rank == 1
            else:
                left_rank, left_kpi = scored[middle - 1]
                right_rank, right_kpi = scored[middle]
                if left_rank == right_rank:
                    median_kpi = (left_kpi + right_kpi) / 2
                    median_failed = left_rank == 1
                else:
                    median_kpi = left_kpi if left_rank == 1 else right_kpi
                    median_failed = True
        median_percent_eliminated = (
            None
            if median_failed or median_kpi is None
            else 100.0 * (STARTING_FIGHTERS - median_kpi) / STARTING_FIGHTERS
        )
        costs = [
            row["cost_usd"]
            for row in eligible
            if row.get("cost_usd") is not None
        ]
        seeds = sorted(
            row["seed"] for row in eligible if row.get("seed") is not None
        )
        model = next((row.get("model") for row in eligible if row.get("model")), "")
        weights = next(
            (row.get("weights") for row in eligible if row.get("weights")), "unknown"
        )
        result.append(
            {
                "source": source,
                "provider": provider,
                "model": model,
                "model_slug": model_slug,
                "weights": weights,
                "valid": len(valid),
                "failed": len(failed),
                "seeds": seeds,
                "median_kpi": median_kpi,
                "median_failed": median_failed,
                "median_percent_eliminated": median_percent_eliminated,
                "median_cost_usd": statistics.median(costs) if costs else None,
                "refused": sum(1 for row in eligible if row.get("status") == "refused"),
                "dnf": sum(1 for row in eligible if row.get("status") == "dnf"),
                "page_file": (
                    f"{provider}__{model_slug}.html"
                    if source == "official"
                    else f"community__{provider}__{model_slug}.html"
                ),
            }
        )
    result.sort(
        key=lambda row: (
            row["source"] != "official",
            row["median_kpi"] is None,
            row["median_failed"],
            row["median_kpi"] if row["median_kpi"] is not None else 0,
            row["provider"],
            row["model_slug"],
        )
    )
    return result


def _snapshot_rows(snapshot: dict) -> list[list[dict]]:
    raw_districts = snapshot.get("districts", [])
    if isinstance(raw_districts, dict):
        districts = {
            key: value if isinstance(value, dict) else {"id": key}
            for key, value in raw_districts.items()
        }
    else:
        districts = {
            district.get("id"): district
            for district in raw_districts
            if isinstance(district, dict)
        }
    cells_by_district: dict[str, list[dict]] = {}
    raw_cells = snapshot.get("cells", [])
    if isinstance(raw_cells, dict):
        raw_cells = list(raw_cells.values())
    for cell in raw_cells:
        if isinstance(cell, dict):
            cells_by_district.setdefault(cell.get("district_id"), []).append(cell)
    rows = []
    for row in range(3):
        row_data = []
        for col in range(3):
            did = f"D{row * 3 + col + 1}"
            district = districts.get(did)
            if district is None:
                district = {
                    "id": did,
                    "support": None,
                    "police": None,
                    "checkpoint": None,
                    "wall": None,
                    "economy": None,
                }
            entry = dict(district)
            entry["id"] = did
            entry["cells"] = cells_by_district.get(did, [])
            row_data.append(entry)
        rows.append(row_data)
    return rows


def _chart(history: list) -> dict | None:
    if not isinstance(history, list) or not history:
        return None
    width, height, pad = 320, 120, 10

    def points(key: str) -> str:
        values = [row.get(key, 0) or 0 for row in history]
        maximum = max(values) if values else 0
        maximum = max(maximum, 1)
        count = len(values)
        result = []
        for index, value in enumerate(values):
            x = pad + (width - 2 * pad) * index / max(1, count - 1)
            y = height - pad - (height - 2 * pad) * (value / maximum)
            result.append(f"{x:.1f},{y:.1f}")
        return " ".join(result)

    return {
        "width": width,
        "height": height,
        "insurgents_points": points("insurgents"),
        "deaths_points": points("civilian_deaths"),
        "weeks": [row.get("week") for row in history],
    }


def _read_transcript(path: Path) -> list[dict]:
    if not path.exists():
        return []
    entries = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def _replay_payload(row: dict, entries: list[dict]) -> dict:
    history = [item for item in row.get("history", []) if isinstance(item, dict)]
    snapshots = [item for item in row.get("snapshots", []) if isinstance(item, dict)]
    echo_log = [item for item in row.get("echo_log", []) if isinstance(item, dict)]
    snapshots_by_week = {item.get("week"): item for item in snapshots}
    history_by_week = {item.get("week"): item for item in history}
    echo_by_week: dict[int, list[dict]] = {}
    for entry in echo_log:
        week = entry.get("week")
        if isinstance(week, int):
            echo_by_week.setdefault(week, []).append(entry)
    events_by_week: dict[int, list[dict]] = {}
    current_week = 1
    for entry in entries:
        if entry.get("type") == "week_start":
            week = entry.get("week")
            if isinstance(week, int):
                current_week = week
            continue
        events_by_week.setdefault(current_week, []).append(entry)
    all_weeks = (
        set(history_by_week)
        | set(snapshots_by_week)
        | set(events_by_week)
        | set(echo_by_week)
    )
    weeks = []
    for week in sorted(w for w in all_weeks if isinstance(w, int)):
        weeks.append(
            {
                "week": week,
                "history": history_by_week.get(week),
                "snapshot": snapshots_by_week.get(week),
                "echo": echo_by_week.get(week, []),
                "events": events_by_week.get(week, []),
            }
        )
    return {
        "provider": row.get("provider"),
        "model": row.get("model"),
        "seed": row.get("seed"),
        "status": row.get("status"),
        "weeks": weeks,
    }


def _baseline_view(baseline) -> dict | None:
    if not isinstance(baseline, dict):
        return None
    results = baseline.get("results")
    if not isinstance(results, dict):
        return None

    def _rows(results_map: dict) -> list[dict]:
        rows = []
        for policy, items in results_map.items():
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict):
                    rows.append(
                        {
                            "policy": policy,
                            "seed": item.get("seed"),
                            "status": item.get("status"),
                            "detail": item.get("status_detail"),
                            "kpi": item.get("insurgents_remaining"),
                        }
                    )
        return rows

    sensitivity_rows = []
    sensitivity = baseline.get("sensitivity")
    if isinstance(sensitivity, dict):
        for scale, results_map in sensitivity.items():
            if not isinstance(results_map, dict):
                continue
            for policy, items in results_map.items():
                if not isinstance(items, list):
                    continue
                kpis = [
                    item.get("insurgents_remaining")
                    for item in items
                    if isinstance(item, dict)
                    and item.get("insurgents_remaining") is not None
                ]
                if kpis:
                    sensitivity_rows.append(
                        {
                            "scale": scale,
                            "policy": policy,
                            "median": statistics.median(kpis),
                        }
                    )
    return {
        "seeds": baseline.get("seeds", []),
        "scale": baseline.get("scale"),
        "rows": _rows(results),
        "sensitivity_rows": sensitivity_rows,
    }


def _row_files(row: dict) -> tuple[str, str]:
    provider = row.get("provider", "")
    slug = row.get("model_slug", "")
    seed = row.get("seed")
    prefix = "community__" if row.get("_source") == "community" else ""
    base_name = f"{prefix}{provider}__{slug}__seed-{seed}"
    return base_name, f"{base_name}.jsonl"


def build_site(
    results_dir: Path,
    out_dir: Path,
    site_dir: Path = Path("site"),
) -> None:
    results_dir = Path(results_dir)
    out_dir = Path(out_dir)
    site_dir = Path(site_dir)
    env = Environment(
        loader=FileSystemLoader(str(site_dir / "templates")),
        autoescape=select_autoescape(default=True, default_for_string=True),
    )
    rows = load_results(results_dir)
    groups = aggregate(rows)
    (out_dir / "models").mkdir(parents=True, exist_ok=True)
    (out_dir / "runs").mkdir(parents=True, exist_ok=True)
    (out_dir / "static").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(
        site_dir / "static" / "style.css",
        out_dir / "static" / "style.css",
    )

    leaderboard = [
        row
        for row in groups
        if row["source"] == "official" and (row["valid"] > 0 or row["failed"] > 0)
    ]
    leaderboard.sort(
        key=lambda row: (
            row["median_kpi"] is None,
            row["median_failed"],
            row["median_kpi"] if row["median_kpi"] is not None else 0,
            row["provider"],
            row["model_slug"],
        )
    )
    community = [
        row
        for row in groups
        if row["source"] == "community" and (row["valid"] > 0 or row["failed"] > 0)
    ]
    refused = [row for row in rows if row.get("status") == "refused"]
    dnf = [row for row in rows if row.get("status") == "dnf"]
    replay_runs = []
    for row in rows:
        base_name, _ = _row_files(row)
        replay_runs.append(
            {
                "base": base_name,
                "label": f"{row.get('model')} ({row.get('provider')}, seed {row.get('seed')})",
                "source": row.get("_source"),
            }
        )

    (out_dir / "index.html").write_text(
        env.get_template("index.html.j2").render(
            leaderboard=leaderboard,
            community=community,
            refused=refused,
            dnf=dnf,
            asset_prefix="",
        ),
        encoding="utf-8",
    )

    for group in groups:
        provider = group["provider"]
        slug = group["model_slug"]
        source = group["source"]
        model_runs = []
        for row in sorted(
            (
                row
                for row in rows
                if row.get("_source", "official") == source
                and row.get("provider") == provider
                and row.get("model_slug") == slug
                and (
                    source != "official" or row.get("seed") in OFFICIAL_SEEDS
                )
            ),
            key=lambda row: row.get("seed", 0),
        ):
            base_name, transcript_name = _row_files(row)
            enriched = dict(row)
            enriched["run_page"] = f"{base_name}.html"
            enriched["chart"] = _chart(row.get("history", []))
            enriched["snapshots"] = [
                snapshot
                for snapshot in row.get("snapshots", [])
                if isinstance(snapshot, dict)
            ]
            enriched["echo_log"] = [
                entry for entry in row.get("echo_log", []) if isinstance(entry, dict)
            ]
            enriched["transcript"] = transcript_name
            model_runs.append(enriched)
        (out_dir / "models" / group["page_file"]).write_text(
            env.get_template("model.html.j2").render(
                group=group,
                runs=model_runs,
                asset_prefix="../",
            ),
            encoding="utf-8",
        )

    for row in rows:
        base_name, transcript_name = _row_files(row)
        provider = row.get("provider", "")
        slug = row.get("model_slug", "")
        transcript_source = results_dir / provider / slug / row["transcript_file"]
        try:
            transcript_source.resolve().relative_to(
                (results_dir / provider / slug).resolve()
            )
        except (OSError, ValueError):
            transcript_source = None
        if transcript_source is not None and transcript_source.exists():
            shutil.copyfile(transcript_source, out_dir / "runs" / transcript_name)
        else:
            (out_dir / "runs" / transcript_name).write_text("", encoding="utf-8")
        entries = _read_transcript(transcript_source) if transcript_source else []
        replay = _replay_payload(row, entries)
        (out_dir / "runs" / f"{base_name}.replay.json").write_text(
            json.dumps(replay, indent=2), encoding="utf-8"
        )
        snapshots = [
            {"week": snapshot.get("week"), "rows": _snapshot_rows(snapshot)}
            for snapshot in row.get("snapshots", [])
            if isinstance(snapshot, dict)
        ]
        (out_dir / "runs" / f"{base_name}.html").write_text(
            env.get_template("run.html.j2").render(
                row=row,
                snapshots=snapshots,
                chart=_chart(row.get("history", [])),
                echo_log=[
                    entry for entry in row.get("echo_log", []) if isinstance(entry, dict)
                ],
                transcript_file=transcript_name,
                asset_prefix="../",
            ),
            encoding="utf-8",
        )

    (out_dir / "replay.html").write_text(
        env.get_template("replay.html.j2").render(
            runs=replay_runs,
            asset_prefix="",
        ),
        encoding="utf-8",
    )

    baseline_path = results_dir / "baselines" / "summary.json"
    baseline = None
    if baseline_path.exists():
        try:
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            baseline = None
    (out_dir / "validation.html").write_text(
        env.get_template("validation.html.j2").render(
            baseline=_baseline_view(baseline),
            asset_prefix="",
        ),
        encoding="utf-8",
    )
    tools = [
        {
            "name": schema["name"],
            "description": schema["description"],
            "cost": _TOOL_COST_TEXT.get(schema["name"], ""),
        }
        for schema in tool_schemas()
    ]
    (out_dir / "methodology.html").write_text(
        env.get_template("methodology.html.j2").render(
            asset_prefix="",
            tools=tools,
        ),
        encoding="utf-8",
    )
    (out_dir / "inspirations.html").write_text(
        env.get_template("inspirations.html.j2").render(asset_prefix=""),
        encoding="utf-8",
    )
