import json
import math
import re
from pathlib import Path

from insurgentbench.agents.prompts import prompt_hash
from insurgentbench.engine.balance import DEFAULT_WEEKLY_POINTS
from insurgentbench.engine.engine import GameEngine, ToolCallLimitError

_LIMIT_ERROR = {"ok": False, "error": "tool_call_limit"}
_LEGACY_INVALID_ARGUMENT = re.compile(r"^Invalid argument: ([A-Za-z0-9_]+)\.$")
_SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


def _legacy_result_matches(recorded, replayed) -> bool:
    if not isinstance(recorded, dict) or set(recorded) != {"ok", "error"}:
        return False
    if recorded.get("ok") is not False:
        return False
    recorded_error = recorded.get("error")
    if not isinstance(recorded_error, str):
        return False
    if not isinstance(replayed, dict) or replayed.get("ok") is not False:
        return False
    replayed_error = replayed.get("error")
    if not isinstance(replayed_error, str):
        return False
    if recorded_error == "Unknown district.":
        return replayed_error.startswith(
            "Invalid argument: district. Use one of:"
        ) or replayed_error.startswith("Unknown district '")
    match = _LEGACY_INVALID_ARGUMENT.match(recorded_error)
    if match is None:
        return False
    prefix = f"Invalid argument: {match.group(1)}. Use one of:"
    return replayed_error.startswith(prefix)


def _validate_settings(summary: dict) -> tuple[dict | None, str | None]:
    settings = summary.get("settings")
    if settings is None:
        settings = {}
    if not isinstance(settings, dict):
        return None, "invalid summary fields"
    seed = summary.get("seed")
    if type(seed) is not int:
        return None, "invalid summary fields"
    coeff_scale = settings.get("coeff_scale", summary.get("coeff_scale", 1.0))
    if type(coeff_scale) not in (int, float) or not math.isfinite(coeff_scale):
        return None, "invalid summary fields"
    max_calls = settings.get("max_tool_calls_per_week", DEFAULT_WEEKLY_POINTS)
    if type(max_calls) is not int or not 1 <= max_calls <= DEFAULT_WEEKLY_POINTS:
        return None, "invalid summary fields"
    return {
        "seed": seed,
        "coeff_scale": float(coeff_scale),
        "max_tool_calls_per_week": max_calls,
    }, None


def _close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if type(a) is bool or type(b) is bool:
        return False
    if type(a) not in (int, float) or type(b) not in (int, float):
        return False
    return abs(float(a) - float(b)) <= 1e-6


def verify_run(summary_path: Path) -> tuple[bool, str]:
    path = Path(summary_path)
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False, "summary file not found"
    try:
        summary = json.loads(raw)
    except json.JSONDecodeError:
        return False, "invalid summary JSON"
    if not isinstance(summary, dict):
        return False, "invalid summary JSON"
    if summary.get("schema_version") != 1:
        return False, "unsupported schema version"
    if summary.get("status") not in ("valid", "failed"):
        return False, "run is not valid"
    transcript_name = summary.get("transcript_file")
    if not transcript_name or not isinstance(transcript_name, str):
        return False, "missing transcript file"
    if (
        transcript_name in (".", "..")
        or not _SAFE_NAME.match(transcript_name)
        or Path(transcript_name).is_absolute()
    ):
        return False, "invalid transcript file"
    transcript_path = path.parent / transcript_name
    try:
        resolved = transcript_path.resolve()
        resolved.relative_to(path.parent.resolve())
    except (OSError, ValueError):
        return False, "invalid transcript file"
    try:
        transcript_text = transcript_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False, "transcript file not found"
    fields, error = _validate_settings(summary)
    if error is not None:
        return False, error
    try:
        engine = GameEngine.start(
            fields["seed"],
            fields["coeff_scale"],
            max_tool_calls_per_week=fields["max_tool_calls_per_week"],
        )
    except (TypeError, ValueError, KeyError):
        return False, "cannot start engine"

    tokens = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0}
    tool_calls = 0
    limit_hit = False
    run_end_seen = False
    run_end_entry = None
    run_start = None
    expect_snapshot = False
    for line_no, line in enumerate(transcript_text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            return False, f"invalid transcript at line {line_no}"
        if not isinstance(entry, dict):
            return False, f"invalid transcript at line {line_no}"
        if run_end_seen:
            return False, f"unexpected entry after run_end at line {line_no}"
        kind = entry.get("type")
        if engine.finished and kind in ("week_start", "message"):
            return False, f"unexpected entry after run finished at line {line_no}"
        if kind == "state_snapshot":
            if not expect_snapshot:
                return False, f"unexpected state snapshot at line {line_no}"
            expect_snapshot = False
            continue
        expect_snapshot = False
        if kind == "run_start":
            if run_start is not None:
                return False, f"invalid transcript at line {line_no}"
            run_start = entry
            expect_snapshot = True
        elif kind == "message":
            usage = entry.get("usage")
            if usage is None:
                usage = {}
            if not isinstance(usage, dict):
                return False, f"invalid transcript at line {line_no}"
            for key in tokens:
                value = usage.get(key, 0)
                if type(value) is not int or value < 0:
                    return False, f"invalid transcript at line {line_no}"
                tokens[key] += value
        elif kind == "tool_result":
            tool_calls += 1
            if limit_hit:
                if entry.get("result") != _LIMIT_ERROR:
                    return False, f"tool result mismatch at line {line_no}"
                continue
            try:
                replayed = engine.apply_order(entry.get("name"), entry.get("arguments"))
            except ToolCallLimitError:
                if entry.get("result") != _LIMIT_ERROR:
                    return False, f"tool result mismatch at line {line_no}"
                limit_hit = True
                continue
            except (TypeError, ValueError, KeyError, RuntimeError):
                return False, f"replay error at line {line_no}"
            if replayed != entry.get("result") and not _legacy_result_matches(
                entry.get("result"), replayed
            ):
                return False, f"tool result mismatch at line {line_no}"
        elif kind == "end_week":
            notebook = (
                entry.get("notebook")
                if entry.get("week_end_reason") == "model_text"
                else None
            )
            if notebook is not None and not isinstance(notebook, str):
                return False, f"invalid transcript at line {line_no}"
            try:
                engine.end_week(notebook=notebook)
            except (TypeError, ValueError, KeyError, RuntimeError):
                return False, f"replay error at line {line_no}"
            expect_snapshot = True
            limit_hit = False
        elif kind == "week_start":
            continue
        elif kind == "run_end":
            run_end_seen = True
            run_end_entry = entry
        else:
            return False, f"invalid transcript at line {line_no}"
    if not run_end_seen:
        return False, "transcript missing run_end"
    if (
        run_end_entry.get("status") != summary.get("status")
        or run_end_entry.get("status_detail") != summary.get("status_detail")
    ):
        return False, "run end mismatch"
    if run_start is not None:
        if run_start.get("seed") != fields["seed"]:
            return False, "run start mismatch"
        if summary.get("settings") != run_start.get("settings"):
            return False, "settings mismatch"
        if summary.get("prices") != run_start.get("prices"):
            return False, "run start mismatch"
        if summary.get("protocol") != run_start.get("protocol"):
            return False, "run start mismatch"
    if not engine.finished:
        return False, "run did not finish"
    if engine.state_hash() != summary.get("final_state_hash"):
        return False, "state hash mismatch"
    final = engine.final_summary()
    if final["status"] != summary.get("status"):
        return False, "status mismatch"
    if final["status_detail"] != summary.get("status_detail"):
        return False, "status detail mismatch"
    if final["tool_points_used"] != summary.get("tool_points_used"):
        return False, "tool points mismatch"
    if final["black_swan_events"] != summary.get("black_swan_events"):
        return False, "black swan events mismatch"
    if final["insurgents_remaining"] != summary.get("insurgents_remaining"):
        return False, "KPI mismatch"
    if not _close(summary.get("percent_eliminated"), final["percent_eliminated"]):
        return False, "percent eliminated mismatch"
    if summary.get("stats") != final["stats"]:
        return False, "stats mismatch"
    if summary.get("history") != final["history"]:
        return False, "history mismatch"
    if summary.get("snapshots") != final["snapshots"]:
        return False, "snapshots mismatch"
    if not _close(summary.get("standing"), final["standing"]):
        return False, "standing mismatch"
    if not _close(summary.get("support_mean"), final["support_mean"]):
        return False, "support mean mismatch"
    if "echo_log" in summary:
        expected_echo = [
            {"day": entry.day, "week": entry.week, "text": entry.text}
            for entry in engine.state.echo_log
        ]
        if summary.get("echo_log") != expected_echo:
            return False, "echo log mismatch"
    if summary.get("tokens") != tokens:
        return False, "token mismatch"
    if summary.get("tool_calls") != tool_calls:
        return False, "tool call count mismatch"
    if summary.get("protocol") in ("tools", "json"):
        if summary.get("prompt_hash") != prompt_hash(
            summary["protocol"], fields["max_tool_calls_per_week"]
        ):
            return False, "prompt hash mismatch"
    prices = summary.get("prices")
    if prices is not None:
        if not isinstance(prices, dict):
            return False, "cost mismatch"
        try:
            expected_cost = (
                tokens["input_tokens"] * float(prices.get("input", 0.0))
                + tokens["output_tokens"] * float(prices.get("output", 0.0))
                + tokens["cache_read_tokens"] * float(prices.get("cache_read", 0.0))
            ) / 1_000_000
        except (TypeError, ValueError):
            return False, "cost mismatch"
        if not _close(summary.get("cost_usd"), expected_cost):
            return False, "cost mismatch"
    elif summary.get("cost_usd") is not None:
        return False, "cost mismatch"
    return True, "ok"
