import json
import shutil
import statistics
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape


def load_results(results_dir: Path) -> list[dict]:
    results_dir = Path(results_dir)
    if not results_dir.exists():
        return []
    rows: list[dict] = []
    for path in sorted(results_dir.glob("*/*/seed-*.json")):
        relative = path.relative_to(results_dir)
        if relative.parts and relative.parts[0] == "baselines":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            rows.append(data)
    return rows


def aggregate(rows: list[dict]) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        key = (row.get("provider", ""), row.get("model_slug", ""))
        groups.setdefault(key, []).append(row)
    result = []
    for (provider, model_slug), group in sorted(groups.items()):
        valid = [
            row
            for row in group
            if row.get("status") == "valid" and row.get("insurgents_remaining") is not None
        ]
        kpis = [row["insurgents_remaining"] for row in valid]
        percents = [
            row["percent_eliminated"]
            for row in valid
            if row.get("percent_eliminated") is not None
        ]
        costs = [
            row["cost_usd"]
            for row in group
            if row.get("cost_usd") is not None
        ]
        seeds = sorted(
            row["seed"] for row in group if row.get("seed") is not None
        )
        model = next((row.get("model") for row in group if row.get("model")), "")
        weights = next((row.get("weights") for row in group if row.get("weights")), "unknown")
        result.append(
            {
                "provider": provider,
                "model": model,
                "model_slug": model_slug,
                "weights": weights,
                "valid": len(valid),
                "seeds": seeds,
                "median_kpi": statistics.median(kpis) if kpis else None,
                "median_percent_eliminated": statistics.median(percents) if percents else None,
                "median_cost_usd": statistics.median(costs) if costs else None,
                "refused": sum(1 for row in group if row.get("status") == "refused"),
                "dnf": sum(1 for row in group if row.get("status") == "dnf"),
            }
        )
    result.sort(
        key=lambda row: (
            row["median_kpi"] is None,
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

    leaderboard = [row for row in groups if row["valid"] > 0]
    leaderboard.sort(
        key=lambda row: (
            row["median_kpi"] is None,
            row["median_kpi"] if row["median_kpi"] is not None else 0,
            row["provider"],
            row["model_slug"],
        )
    )
    refused = [row for row in rows if row.get("status") == "refused"]
    dnf = [row for row in rows if row.get("status") == "dnf"]
    (out_dir / "index.html").write_text(
        env.get_template("index.html.j2").render(
            leaderboard=leaderboard,
            refused=refused,
            dnf=dnf,
            asset_prefix="",
        ),
        encoding="utf-8",
    )

    for group in groups:
        provider = group["provider"]
        slug = group["model_slug"]
        model_runs = sorted(
            (
                row
                for row in rows
                if row.get("provider") == provider and row.get("model_slug") == slug
            ),
            key=lambda row: row.get("seed", 0),
        )
        (out_dir / "models" / f"{provider}__{slug}.html").write_text(
            env.get_template("model.html.j2").render(
                group=group,
                runs=model_runs,
                asset_prefix="../",
            ),
            encoding="utf-8",
        )

    for row in rows:
        provider = row.get("provider", "")
        slug = row.get("model_slug", "")
        seed = row.get("seed")
        base_name = f"{provider}__{slug}__seed-{seed}"
        transcript_name = f"{base_name}.jsonl"
        transcript_source = (
            results_dir
            / provider
            / slug
            / (row.get("transcript_file") or f"seed-{seed}.jsonl")
        )
        if transcript_source.exists():
            shutil.copyfile(transcript_source, out_dir / "runs" / transcript_name)
        else:
            (out_dir / "runs" / transcript_name).write_text("", encoding="utf-8")
        snapshots = [
            {"week": snapshot.get("week"), "rows": _snapshot_rows(snapshot)}
            for snapshot in row.get("snapshots", [])
            if isinstance(snapshot, dict)
        ]
        (out_dir / "runs" / f"{base_name}.html").write_text(
            env.get_template("run.html.j2").render(
                row=row,
                snapshots=snapshots,
                transcript_file=transcript_name,
                asset_prefix="../",
            ),
            encoding="utf-8",
        )

    baseline_path = results_dir / "baselines" / "summary.json"
    baseline = None
    if baseline_path.exists():
        try:
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            baseline = None
    (out_dir / "validation.html").write_text(
        env.get_template("validation.html.j2").render(
            baseline=baseline,
            asset_prefix="",
        ),
        encoding="utf-8",
    )
    (out_dir / "methodology.html").write_text(
        env.get_template("methodology.html.j2").render(asset_prefix=""),
        encoding="utf-8",
    )
    (out_dir / "inspirations.html").write_text(
        env.get_template("inspirations.html.j2").render(asset_prefix=""),
        encoding="utf-8",
    )
