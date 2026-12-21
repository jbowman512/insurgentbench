import json
from pathlib import Path

from insurgentbench.engine.engine import GameEngine, ToolCallLimitError

_LIMIT_ERROR = {"ok": False, "error": "tool_call_limit"}


def verify_run(summary_path: Path) -> tuple[bool, str]:
    path = Path(summary_path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return False, "summary file not found"
    try:
        summary = json.loads(raw)
    except json.JSONDecodeError:
        return False, "invalid summary JSON"
    if not isinstance(summary, dict):
        return False, "invalid summary JSON"
    if summary.get("schema_version") != 1:
        return False, "unsupported schema version"
    if summary.get("status") != "valid":
        return False, "run is not valid"
    transcript_name = summary.get("transcript_file")
    if not transcript_name:
        return False, "missing transcript file"
    transcript_path = path.parent / transcript_name
    try:
        transcript_text = transcript_path.read_text(encoding="utf-8")
    except OSError:
        return False, "transcript file not found"
    try:
        seed = int(summary["seed"])
        settings = summary.get("settings") or {}
        coeff_scale = float(settings.get("coeff_scale", summary.get("coeff_scale", 1.0)))
    except (KeyError, TypeError, ValueError):
        return False, "invalid summary fields"
    try:
        engine = GameEngine.start(seed, coeff_scale)
    except (TypeError, ValueError, KeyError):
        return False, "cannot start engine"
    for line_no, line in enumerate(transcript_text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            return False, f"invalid transcript at line {line_no}"
        if not isinstance(entry, dict):
            return False, f"invalid transcript at line {line_no}"
        kind = entry.get("type")
        if kind == "tool_result":
            try:
                replayed = engine.apply_order(entry.get("name"), entry.get("arguments"))
            except ToolCallLimitError:
                if entry.get("result") != _LIMIT_ERROR:
                    return False, f"tool result mismatch at line {line_no}"
                continue
            except (TypeError, ValueError, KeyError):
                return False, f"replay error at line {line_no}"
            if replayed != entry.get("result"):
                return False, f"tool result mismatch at line {line_no}"
        elif kind == "end_week":
            notebook = (
                entry.get("notebook")
                if entry.get("week_end_reason") == "model_text"
                else None
            )
            try:
                engine.end_week(notebook=notebook)
            except (TypeError, ValueError, KeyError):
                return False, f"replay error at line {line_no}"
    if not engine.finished:
        return False, "run did not finish"
    if engine.state_hash() != summary.get("final_state_hash"):
        return False, "state hash mismatch"
    if engine.final_summary()["insurgents_remaining"] != summary.get("insurgents_remaining"):
        return False, "KPI mismatch"
    return True, "ok"
