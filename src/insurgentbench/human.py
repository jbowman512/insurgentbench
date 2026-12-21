import json
import re

from insurgentbench.engine.engine import GameEngine, ToolCallLimitError
from insurgentbench.engine.tools import tool_schemas
from insurgentbench.engine.views import render_briefing_text

_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(?:\d+\.\d*|\.\d+)$")


class CommandError(ValueError):
    pass


def _parse_value(raw: str):
    if raw == "true":
        return True
    if raw == "false":
        return False
    if _INT_RE.match(raw):
        return int(raw)
    if _FLOAT_RE.match(raw):
        return float(raw)
    return raw


def parse_command(line: str) -> tuple[str, dict]:
    stripped = line.strip()
    if not stripped:
        return "", {}
    if stripped == "help":
        return "help", {}
    if stripped == "brief":
        return "brief", {}
    if stripped == "orders":
        return "orders", {}
    if stripped[:3] == "end" and (len(stripped) == 3 or stripped[3].isspace()):
        return "end", {"notebook": stripped[3:].strip()}
    parts = stripped.split()
    name = parts[0]
    args = {}
    for token in parts[1:]:
        if "=" not in token:
            raise CommandError("Use key=value for tool arguments.")
        key, raw = token.split("=", 1)
        args[key] = _parse_value(raw)
    return name, args


def format_help() -> str:
    lines = [
        "Commands:",
        "help - show this help",
        "brief - show the current briefing",
        "orders - show the queued orders",
        "end [notebook] - end the week",
        "Use key=value for tool arguments.",
        "Tools:",
    ]
    for schema in tool_schemas():
        lines.append(f"- {schema['name']}: {schema['description']}")
    return "\n".join(lines)


def play(seed: int, input_fn=input, output_fn=print, coeff_scale: float = 1.0) -> dict:
    engine = GameEngine.start(seed, coeff_scale)
    while not engine.finished:
        output_fn(render_briefing_text(engine.briefing()))
        ended_week = False
        while not ended_week and not engine.finished:
            try:
                line = input_fn("> ")
            except (EOFError, StopIteration):
                line = "end"
            try:
                name, args = parse_command(line)
            except CommandError as exc:
                output_fn(str(exc))
                continue
            if not name:
                continue
            if name == "help":
                output_fn(format_help())
                continue
            if name == "brief":
                output_fn(render_briefing_text(engine.briefing()))
                continue
            if name == "orders":
                if not engine.state.order_queue:
                    output_fn("No orders queued.")
                else:
                    for order in engine.state.order_queue:
                        output_fn(f"{order.tool} {order.args}")
                continue
            if name == "end":
                engine.end_week(notebook=args.get("notebook") or None)
                ended_week = True
            else:
                try:
                    result = engine.apply_order(name, args)
                except ToolCallLimitError:
                    output_fn("Tool call limit reached. The week ends.")
                    engine.end_week()
                    ended_week = True
                else:
                    output_fn(json.dumps(result))
            if engine.finished:
                summary = engine.final_summary()
                output_fn(f"insurgents_remaining: {summary['insurgents_remaining']}")
                output_fn(f"percent_eliminated: {summary['percent_eliminated']}")
                output_fn(f"stats: {json.dumps(summary['stats'])}")
                return summary
    return engine.final_summary()
