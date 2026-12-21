import json
import math
from pathlib import Path

_KEYS = {
    "provider",
    "model",
    "base_url",
    "api_key_env",
    "seeds",
    "out",
    "weights",
    "max_tokens",
    "temperature",
    "max_tool_calls_per_week",
    "max_wall_seconds",
    "coeff_scale",
    "timeout",
    "retries",
    "retry_backoff",
    "prices",
    "extra_body",
}
_PROVIDERS = ("openai", "anthropic", "json")
_WEIGHTS = ("open", "closed", "unknown")
_PRICE_KEYS = ("input", "output", "cache_read")


def _number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def load_run_config(path: Path) -> dict:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"Config file not found: {path}.") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid config JSON.") from exc
    if not isinstance(data, dict):
        raise ValueError("Config must be a JSON object.")
    unknown = sorted(set(data) - _KEYS)
    if unknown:
        raise ValueError(f"Unknown config key: {unknown[0]}.")
    for key in ("provider", "model", "base_url", "api_key_env", "out"):
        if key in data and (not isinstance(data[key], str) or not data[key]):
            raise ValueError(f"Invalid config value: {key}.")
    if "provider" in data and data["provider"] not in _PROVIDERS:
        raise ValueError("Invalid config value: provider.")
    if "weights" in data and data["weights"] not in _WEIGHTS:
        raise ValueError("Invalid config value: weights.")
    if "seeds" in data:
        seeds = data["seeds"]
        if (
            not isinstance(seeds, list)
            or not seeds
            or any(type(seed) is not int for seed in seeds)
        ):
            raise ValueError("Invalid config value: seeds.")
    for key in ("max_tokens", "max_tool_calls_per_week", "retries"):
        if key in data:
            value = data[key]
            if type(value) is not int or value < 1:
                raise ValueError(f"Invalid config value: {key}.")
    if "max_tool_calls_per_week" in data and data["max_tool_calls_per_week"] > 30:
        raise ValueError("Invalid config value: max_tool_calls_per_week.")
    for key in ("temperature", "max_wall_seconds", "coeff_scale", "timeout"):
        if key in data:
            value = data[key]
            if not _number(value):
                raise ValueError(f"Invalid config value: {key}.")
            if key != "temperature" and value <= 0:
                raise ValueError(f"Invalid config value: {key}.")
    if "retry_backoff" in data:
        backoff = data["retry_backoff"]
        if not isinstance(backoff, list) or any(
            not _number(value) or value < 0 for value in backoff
        ):
            raise ValueError("Invalid config value: retry_backoff.")
    if "prices" in data:
        prices = data["prices"]
        if not isinstance(prices, dict):
            raise ValueError("Invalid config value: prices.")
        if set(prices) - set(_PRICE_KEYS):
            raise ValueError("Invalid config value: prices.")
        if any(
            not _number(value) or value < 0 for value in prices.values()
        ):
            raise ValueError("Invalid config value: prices.")
    if "extra_body" in data and not isinstance(data["extra_body"], dict):
        raise ValueError("Invalid config value: extra_body.")
    return data
