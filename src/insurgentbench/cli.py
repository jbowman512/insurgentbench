import argparse
import json
import os
import sys
from pathlib import Path

from insurgentbench.agents.loop import RunSettings, model_slug, run_episode
from insurgentbench.agents.providers import (
    AnthropicProvider,
    JsonProtocolProvider,
    OpenAIChatProvider,
    Provider,
)
from insurgentbench.agents.verify import verify_run
from insurgentbench.baselines.policies import run_all
from insurgentbench.engine.config import OFFICIAL_SEEDS

_DEFAULT_BASE_URL = {
    "openai": "https://api.openai.com/v1",
    "json": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
}
_DEFAULT_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "json": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}


def _parse_seeds(value: str) -> list[int]:
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if not parts:
        raise argparse.ArgumentTypeError("At least one seed is required.")
    try:
        return [int(part) for part in parts]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "Seeds must be comma-separated integers."
        ) from exc


def build_provider(
    kind: str,
    model: str,
    base_url: str,
    api_key: str,
    settings: RunSettings,
) -> Provider:
    if kind == "openai":
        return OpenAIChatProvider(
            model,
            base_url,
            api_key,
            max_tokens=settings.max_tokens,
            temperature=settings.temperature,
        )
    if kind == "anthropic":
        return AnthropicProvider(
            model,
            base_url=base_url,
            api_key=api_key,
            max_tokens=settings.max_tokens,
            temperature=settings.temperature,
        )
    if kind == "json":
        return JsonProtocolProvider(
            model,
            base_url,
            api_key,
            max_tokens=settings.max_tokens,
            temperature=settings.temperature,
        )
    raise ValueError(f"Unknown provider: {kind}")


def _command_run(args) -> int:
    base_url = args.base_url or _DEFAULT_BASE_URL[args.provider]
    key_env = args.api_key_env or _DEFAULT_KEY_ENV[args.provider]
    api_key = os.environ.get(key_env)
    if not api_key:
        print(f"Missing API key in {key_env}.", file=sys.stderr)
        return 1
    prices = None
    if any(
        value is not None
        for value in (args.price_input, args.price_output, args.price_cache_read)
    ):
        prices = {
            "input": args.price_input or 0.0,
            "output": args.price_output or 0.0,
            "cache_read": args.price_cache_read or 0.0,
        }
    settings = RunSettings(
        provider=args.provider,
        model=args.model,
        base_url=base_url,
        weights=args.weights,
        max_tokens=args.max_tokens,
        temperature=args.temperature,
        max_tool_calls_per_week=args.max_tool_calls_per_week,
        max_wall_seconds=args.max_wall_seconds,
        coeff_scale=args.coeff_scale,
        price_overrides=prices,
    )
    provider = build_provider(args.provider, args.model, base_url, api_key, settings)
    out_dir = Path(args.out) / args.provider / model_slug(args.model)
    seeds = args.seeds
    all_valid = True
    for seed in seeds:
        summary = run_episode(seed, provider, settings, out_dir)
        print(f"seed {seed}: {summary['status']} kpi={summary['insurgents_remaining']}")
        if summary["status"] != "valid":
            all_valid = False
    return 0 if all_valid else 1


def _collect_verify_paths(paths: list[str]) -> list[Path]:
    result: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            result.extend(sorted(path.rglob("seed-*.json")))
        else:
            result.append(path)
    return result


def _command_verify(args) -> int:
    all_ok = True
    for path in _collect_verify_paths(args.paths):
        try:
            ok, reason = verify_run(path)
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            ok, reason = False, f"verification error: {type(exc).__name__}"
        if ok:
            print(f"OK {path}")
        else:
            print(f"FAIL {path}: {reason}")
            all_ok = False
    return 0 if all_ok else 1


def _command_play(args) -> int:
    from insurgentbench.human import play

    play(args.seed, coeff_scale=args.coeff_scale)
    return 0


def _command_build_site(args) -> int:
    from insurgentbench.sitegen.build import build_site

    build_site(Path(args.results), Path(args.out), Path(args.site))
    return 0


def _command_baseline(args) -> int:
    seeds = args.seeds
    results = run_all(seeds=tuple(seeds))
    sensitivity = {
        str(scale): run_all(seeds=tuple(seeds), coeff_scale=scale)
        for scale in (0.8, 1.2)
    }
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "seeds": seeds,
        "scale": 1.0,
        "results": results,
        "sensitivity": sensitivity,
    }
    (out_dir / "summary.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("policy seed insurgents_remaining")
    for policy, rows in results.items():
        for row in rows:
            print(f"{policy} {row['seed']} {row['insurgents_remaining']}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="insurgentbench",
        description="Run and verify InsurgentBench campaigns.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run a model on one or more seeds.")
    run_parser.add_argument("--provider", required=True, choices=["openai", "anthropic", "json"])
    run_parser.add_argument("--model", required=True)
    run_parser.add_argument("--base-url", default=None)
    run_parser.add_argument("--api-key-env", default=None)
    run_parser.add_argument("--seeds", type=_parse_seeds, default=list(OFFICIAL_SEEDS))
    run_parser.add_argument("--out", default="results")
    run_parser.add_argument("--weights", default="unknown", choices=["open", "closed", "unknown"])
    run_parser.add_argument("--max-tokens", type=int, default=32000)
    run_parser.add_argument("--temperature", type=float, default=0.0)
    run_parser.add_argument("--max-tool-calls-per-week", type=int, default=30)
    run_parser.add_argument("--max-wall-seconds", type=float, default=3600.0)
    run_parser.add_argument("--coeff-scale", type=float, default=1.0)
    run_parser.add_argument("--price-input", type=float, default=None)
    run_parser.add_argument("--price-output", type=float, default=None)
    run_parser.add_argument("--price-cache-read", type=float, default=None)
    run_parser.set_defaults(func=_command_run)

    verify_parser = subparsers.add_parser("verify", help="Replay result files and check them.")
    verify_parser.add_argument("paths", nargs="+")
    verify_parser.set_defaults(func=_command_verify)

    baseline_parser = subparsers.add_parser("baseline", help="Run the scripted baselines.")
    baseline_parser.add_argument("--out", default="results/baselines")
    baseline_parser.add_argument("--seeds", type=_parse_seeds, default=list(OFFICIAL_SEEDS))
    baseline_parser.set_defaults(func=_command_baseline)

    play_parser = subparsers.add_parser("play", help="Play a campaign in the terminal.")
    play_parser.add_argument("--seed", type=int, default=101)
    play_parser.add_argument("--coeff-scale", type=float, default=1.0)
    play_parser.set_defaults(func=_command_play)

    site_parser = subparsers.add_parser("build-site", help="Build the static leaderboard site.")
    site_parser.add_argument("--results", default="results")
    site_parser.add_argument("--out", default="site/dist")
    site_parser.add_argument("--site", default="site")
    site_parser.set_defaults(func=_command_build_site)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
