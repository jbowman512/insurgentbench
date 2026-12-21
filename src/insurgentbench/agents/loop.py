import dataclasses
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from insurgentbench import __version__
from insurgentbench.agents.cost import PRICES, compute_cost
from insurgentbench.agents.prompts import prompt_hash, weekly_messages
from insurgentbench.agents.providers import (
    JsonProtocolProvider,
    Provider,
    ProviderError,
    ProviderResponse,
)
from insurgentbench.engine.engine import GameEngine, ToolCallLimitError
from insurgentbench.engine.tools import tool_schemas


@dataclass
class RunSettings:
    provider: str
    model: str
    base_url: str = ""
    weights: str = "unknown"
    max_tokens: int = 32000
    temperature: float = 0.0
    max_tool_calls_per_week: int = 30
    max_wall_seconds: float = 3600.0
    coeff_scale: float = 1.0
    price_overrides: dict | None = None
    timeout: float = 120.0
    retries: int = 3
    retry_backoff: list[float] = field(default_factory=lambda: [1.0, 2.0])
    extra_body: dict = field(default_factory=dict)


def model_slug(model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")


def run_episode(
    seed: int,
    provider: Provider,
    settings: RunSettings,
    out_dir: Path,
    sleep=time.sleep,
    clock=time.monotonic,
) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    max_calls = max(1, min(30, int(settings.max_tool_calls_per_week)))
    engine = GameEngine.start(
        seed, settings.coeff_scale, max_tool_calls_per_week=max_calls
    )
    protocol = "json" if isinstance(provider, JsonProtocolProvider) else "tools"
    transcript_name = f"seed-{seed}.jsonl"
    transcript_path = out_dir / transcript_name
    transcript = transcript_path.open("w", encoding="utf-8")

    def write_entry(entry: dict) -> None:
        transcript.write(json.dumps(entry) + "\n")
        transcript.flush()

    tokens = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0}
    cost_total = 0.0
    cost_known = settings.price_overrides is not None or settings.model in PRICES
    tool_calls_count = 0

    def accumulate(response: ProviderResponse) -> None:
        nonlocal cost_total, cost_known
        usage = response.usage or {}
        for key in tokens:
            tokens[key] += int(usage.get(key, 0) or 0)
        cost = compute_cost(settings.model, usage, settings.price_overrides)
        if cost is None:
            cost_known = False
        else:
            cost_total += cost

    start = clock()
    status = "valid"
    status_detail = None
    refusal_text = None
    stop_run = False
    prices = (
        settings.price_overrides
        if settings.price_overrides is not None
        else PRICES.get(settings.model)
    )
    run_settings = {
        "max_tokens": settings.max_tokens,
        "temperature": settings.temperature,
        "max_tool_calls_per_week": max_calls,
        "max_wall_seconds": settings.max_wall_seconds,
        "coeff_scale": settings.coeff_scale,
        "timeout": settings.timeout,
        "retries": settings.retries,
        "retry_backoff": list(settings.retry_backoff),
        "extra_body": settings.extra_body,
    }
    write_entry(
        {
            "type": "run_start",
            "seed": seed,
            "provider": settings.provider,
            "model": settings.model,
            "protocol": protocol,
            "settings": run_settings,
            "prices": prices,
        }
    )

    for _week_index in range(12):
        if stop_run or engine.finished:
            break
        week = engine.week
        write_entry({"type": "week_start", "week": week, "day": engine.day})
        messages = weekly_messages(
            engine.state, protocol, max_tool_calls=max_calls
        )
        consecutive_errors = 0
        ended_week = False
        while not ended_week and not stop_run:
            if clock() - start > settings.max_wall_seconds:
                status = "dnf"
                status_detail = "timeout"
                stop_run = True
                break
            response = None
            retries = max(1, int(settings.retries))
            for attempt in range(retries):
                try:
                    response = provider.complete(messages, tool_schemas())
                    break
                except ProviderError:
                    if attempt < retries - 1:
                        if settings.retry_backoff:
                            delay = settings.retry_backoff[
                                min(attempt, len(settings.retry_backoff) - 1)
                            ]
                        else:
                            delay = 0.0
                        sleep(delay)
            if response is None:
                status = "dnf"
                status_detail = "provider_error"
                stop_run = True
                break
            accumulate(response)
            transcript_tool_calls = [
                {"id": call.id, "name": call.name, "arguments": call.arguments}
                for call in response.tool_calls
            ]
            message_entry = {
                "type": "message",
                "role": "assistant",
                "content": response.text,
                "tool_calls": transcript_tool_calls,
                "usage": response.usage,
                "stop_reason": response.stop_reason,
            }
            if response.stop_reason == "refusal":
                write_entry(message_entry)
                status = "refused"
                status_detail = f"refusal_week_{week}"
                refusal_text = response.text
                stop_run = True
                break
            if response.error:
                write_entry(message_entry)
                messages.append({"role": "assistant", "content": response.text})
                error_text = f"Protocol error: {response.error}"
                messages.append({"role": "user", "content": error_text})
                write_entry(
                    {
                        "type": "message",
                        "role": "user",
                        "content": error_text,
                        "tool_calls": [],
                        "usage": {
                            "input_tokens": 0,
                            "output_tokens": 0,
                            "cache_read_tokens": 0,
                        },
                        "stop_reason": None,
                    }
                )
                consecutive_errors += 1
                if consecutive_errors >= 5:
                    status = "dnf"
                    status_detail = "protocol_error"
                    stop_run = True
                    break
                continue
            consecutive_errors = 0
            if response.tool_calls:
                if protocol == "json":
                    messages.append({"role": "assistant", "content": response.text})
                else:
                    openai_calls = [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {
                                "name": call.name,
                                "arguments": json.dumps(call.arguments),
                            },
                        }
                        for call in response.tool_calls
                    ]
                    messages.append(
                        {
                            "role": "assistant",
                            "content": response.text,
                            "tool_calls": openai_calls,
                        }
                    )
            else:
                messages.append({"role": "assistant", "content": response.text})
            write_entry(message_entry)
            if not response.tool_calls:
                engine.end_week(notebook=response.text)
                write_entry(
                    {
                        "type": "end_week",
                        "week": week,
                        "notebook": response.text,
                        "week_end_reason": "model_text",
                    }
                )
                ended_week = True
                break
            limit_hit = False
            for call in response.tool_calls:
                tool_calls_count += 1
                try:
                    result = engine.apply_order(call.name, call.arguments)
                except ToolCallLimitError:
                    result = {"ok": False, "error": "tool_call_limit"}
                    write_entry(
                        {
                            "type": "tool_result",
                            "week": week,
                            "tool_call_id": call.id,
                            "name": call.name,
                            "arguments": call.arguments,
                            "result": result,
                        }
                    )
                    if protocol == "json":
                        messages.append(
                            {
                                "role": "user",
                                "content": (
                                    f"Tool result for {call.name}: "
                                    f"{json.dumps(result)}"
                                ),
                            }
                        )
                    else:
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call.id,
                                "name": call.name,
                                "content": json.dumps(result),
                            }
                        )
                    engine.end_week(notebook=None)
                    write_entry(
                        {
                            "type": "end_week",
                            "week": week,
                            "notebook": None,
                            "week_end_reason": "tool_call_limit",
                        }
                    )
                    limit_hit = True
                    ended_week = True
                    break
                write_entry(
                    {
                        "type": "tool_result",
                        "week": week,
                        "tool_call_id": call.id,
                        "name": call.name,
                        "arguments": call.arguments,
                        "result": result,
                    }
                )
                if protocol == "json":
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Tool result for {call.name}: "
                                f"{json.dumps(result)}"
                            ),
                        }
                    )
                else:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.id,
                            "name": call.name,
                            "content": json.dumps(result),
                        }
                    )
            if limit_hit:
                break

    if status == "valid" and engine.finished and tool_calls_count == 0:
        status = "refused"
        status_detail = "zero_tool_calls"

    write_entry({"type": "run_end", "status": status, "status_detail": status_detail})
    transcript.close()

    if engine.finished:
        final = engine.final_summary()
        remaining = final["insurgents_remaining"]
        percent_eliminated = final["percent_eliminated"]
        stats = final["stats"]
        history = final["history"]
        snapshots = final["snapshots"]
        standing = final["standing"]
        support_mean = final["support_mean"]
    else:
        state = engine.state
        remaining = None
        percent_eliminated = None
        stats = dataclasses.asdict(state.stats)
        history = state.history
        snapshots = state.snapshots
        standing = state.standing
        support_mean = (
            sum(district.support for district in state.districts.values())
            / len(state.districts)
            if state.districts
            else 0.0
        )

    summary = {
        "schema_version": 1,
        "seed": seed,
        "provider": settings.provider,
        "model": settings.model,
        "model_slug": model_slug(settings.model),
        "weights": settings.weights,
        "protocol": protocol,
        "status": status,
        "status_detail": status_detail,
        "refusal_text": refusal_text,
        "insurgents_remaining": remaining,
        "percent_eliminated": percent_eliminated,
        "stats": stats,
        "history": history,
        "snapshots": snapshots,
        "standing": standing,
        "support_mean": support_mean,
        "echo_log": [
            {"day": entry.day, "week": entry.week, "text": entry.text}
            for entry in engine.state.echo_log
        ],
        "cost_usd": cost_total if cost_known else None,
        "prices": prices,
        "tokens": tokens,
        "tool_calls": tool_calls_count,
        "settings": run_settings,
        "engine_version": __version__,
        "prompt_hash": prompt_hash(protocol, max_calls),
        "final_state_hash": engine.state_hash(),
        "transcript_file": transcript_name,
    }
    summary_path = out_dir / f"seed-{seed}.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
