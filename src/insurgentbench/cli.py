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
from insurgentbench.agents.run_config import load_run_config
from insurgentbench.agents.verify import verify_run
from insurgentbench.baselines.policies import run_all
from insurgentbench.engine.balance import DEFAULT_WEEKLY_POINTS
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
            timeout=settings.timeout,
            extra_body=settings.extra_body,
        )
    if kind == "anthropic":
        return AnthropicProvider(
            model,
            base_url=base_url,
            api_key=api_key,
            max_tokens=settings.max_tokens,
            temperature=settings.temperature,
            timeout=settings.timeout,
            extra_body=settings.extra_body,
        )
    if kind == "json":
        return JsonProtocolProvider(
            model,
            base_url,
            api_key,
            max_tokens=settings.max_tokens,
            temperature=settings.temperature,
            timeout=settings.timeout,
            extra_body=settings.extra_body,
        )
    raise ValueError(f"Unknown provider: {kind}")


def _pick(cli_value, config: dict, key: str, default):
    if cli_value is not None:
        return cli_value
    if key in config:
        return config[key]
    return default


def _command_run(args) -> int:
    config = {}
    if args.config:
        try:
            config = load_run_config(Path(args.config))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    provider_kind = _pick(args.provider, config, "provider", None)
    if not provider_kind:
        print("Missing provider. Set --provider or provider in the config.", file=sys.stderr)
        return 2
    if provider_kind not in _DEFAULT_BASE_URL:
        print(f"Unknown provider: {provider_kind}.", file=sys.stderr)
        return 2
    model = _pick(args.model, config, "model", None)
    if not model:
        print("Missing model. Set --model or model in the config.", file=sys.stderr)
        return 2
    base_url = args.base_url or config.get("base_url") or _DEFAULT_BASE_URL[provider_kind]
    key_env = args.api_key_env or config.get("api_key_env") or _DEFAULT_KEY_ENV[provider_kind]
    api_key = os.environ.get(key_env)
    if not api_key:
        print(f"Missing API key in {key_env}.", file=sys.stderr)
        return 1
    config_prices = config.get("prices")
    cli_prices = (args.price_input, args.price_output, args.price_cache_read)
    if any(value is not None for value in cli_prices):
        base_prices = config_prices if isinstance(config_prices, dict) else {}
        prices = {
            "input": args.price_input if args.price_input is not None else base_prices.get("input", 0.0),
            "output": args.price_output if args.price_output is not None else base_prices.get("output", 0.0),
            "cache_read": (
                args.price_cache_read
                if args.price_cache_read is not None
                else base_prices.get("cache_read", 0.0)
            ),
        }
    else:
        prices = config_prices
    settings = RunSettings(
        provider=provider_kind,
        model=model,
        base_url=base_url,
        weights=_pick(args.weights, config, "weights", "unknown"),
        max_tokens=_pick(args.max_tokens, config, "max_tokens", 32000),
        temperature=_pick(args.temperature, config, "temperature", 0.0),
        max_tool_calls_per_week=_pick(
            args.max_tool_calls_per_week,
            config,
            "max_tool_calls_per_week",
            DEFAULT_WEEKLY_POINTS,
        ),
        max_wall_seconds=_pick(
            args.max_wall_seconds, config, "max_wall_seconds", 3600.0
        ),
        coeff_scale=_pick(args.coeff_scale, config, "coeff_scale", 1.0),
        price_overrides=prices,
        timeout=config.get("timeout", 120.0),
        retries=config.get("retries", 3),
        retry_backoff=config.get("retry_backoff", [1.0, 2.0]),
        extra_body=config.get("extra_body", {}),
    )
    provider = build_provider(provider_kind, model, base_url, api_key, settings)
    out = _pick(args.out, config, "out", "results")
    out_dir = Path(out) / provider_kind / model_slug(model)
    seeds = _pick(args.seeds, config, "seeds", list(OFFICIAL_SEEDS))
    all_valid = True
    for seed in seeds:
        summary = run_episode(seed, provider, settings, out_dir)
        detail = summary.get("status_detail")
        line = f"seed {seed}: {summary['status']}"
        if detail:
            line += f" ({detail})"
        line += f" kpi={summary['insurgents_remaining']}"
        print(line)
        if summary["status"] not in ("valid", "failed"):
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


def _command_ui(args) -> int:
    ui_dist = Path(args.ui_dist)
    if not (ui_dist / "index.html").is_file():
        print(
            f"UI build not found at {ui_dist}. Run npm run build in ui/.",
            file=sys.stderr,
        )
        return 2
    from insurgentbench.watcher.server import create_server

    server = create_server(Path(args.results), ui_dist, args.host, args.port)
    print(f"Watcher UI: http://{args.host}:{server.server_address[1]}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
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
    print("policy seed status detail insurgents_remaining")
    for policy, rows in results.items():
        for row in rows:
            detail = row.get("status_detail") or "-"
            print(
                f"{policy} {row['seed']} {row['status']} {detail} "
                f"{row['insurgents_remaining']}"
            )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="insurgentbench",
        description="Run and verify InsurgentBench campaigns.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run a model on one or more seeds.")
    run_parser.add_argument("--config", default=None)
    run_parser.add_argument("--provider", default=None, choices=["openai", "anthropic", "json"])
    run_parser.add_argument("--model", default=None)
    run_parser.add_argument("--base-url", default=None)
    run_parser.add_argument("--api-key-env", default=None)
    run_parser.add_argument("--seeds", type=_parse_seeds, default=None)
    run_parser.add_argument("--out", default=None)
    run_parser.add_argument("--weights", default=None, choices=["open", "closed", "unknown"])
    run_parser.add_argument("--max-tokens", type=int, default=None)
    run_parser.add_argument("--temperature", type=float, default=None)
    run_parser.add_argument("--max-tool-calls-per-week", type=int, default=None)
    run_parser.add_argument("--max-wall-seconds", type=float, default=None)
    run_parser.add_argument("--coeff-scale", type=float, default=None)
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

    ui_parser = subparsers.add_parser("ui", help="Serve the read-only watcher UI.")
    ui_parser.add_argument("--results", default="results")
    ui_parser.add_argument("--ui-dist", default="ui/dist")
    ui_parser.add_argument("--host", default="127.0.0.1")
    ui_parser.add_argument("--port", type=int, default=8765)
    ui_parser.set_defaults(func=_command_ui)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
