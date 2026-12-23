# Repository Guide

## Install

Run this command from the repository root:

```bash
python -m pip install -e ".[dev]"
```

## Test

Run the full suite with `pytest -q`. Run one file with `pytest tests/test_package.py -v`.

## Run

Use these commands from the repository root:

```bash
insurgentbench run --provider openai --model MODEL_ID --out results
insurgentbench run --config configs/run.json
insurgentbench play --seed 101
insurgentbench verify results/openai/MODEL_SLUG/seed-101.json
insurgentbench baseline --out results/baselines
insurgentbench build-site --results results --out site/dist --site site
```

## Layout

- `src/insurgentbench/engine/` holds the pure engine and state model.
- `src/insurgentbench/engine/balance.py` holds shared point costs, weekly caps, failure thresholds, and timing text.
- `src/insurgentbench/engine/black_swan.py` holds the black-swan schedule, warnings, and event handlers.
- `src/insurgentbench/agents/` holds providers, prompts, cost, loop, and verification.
- `src/insurgentbench/baselines/` holds scripted policies.
- `src/insurgentbench/sitegen/` holds the static site builder.
- `src/insurgentbench/watcher/` holds the local watcher server and stream code.
- `src/insurgentbench/cli.py` holds the command line interface.
- `src/insurgentbench/human.py` holds terminal play mode.
- `site/` holds templates and static assets.
- `ui/` holds the watcher UI source and browser tests.
- `configs/` holds example run configuration files.
- `tests/` holds pytest tests.
- `docs/` holds user docs and design records.
- `results/` holds published runs and baseline output.

## Rules

- Keep the engine pure and deterministic. Take randomness only from `src/insurgentbench/engine/rng.py`.
- Import `check` and `roll` directly from `.rng` in engine modules.
- Keep runtime dependencies to `httpx` and `jinja2`. Use `pytest` for tests.
- Write user-facing docs, CLI help, and commit messages in Simplified Technical English.
- Use repository-relative paths only. Do not add home-directory paths.
- Keep all 20 tools and their costs in sync across the engine, docs, and tests.
- Build tool schemas, prompts, briefing risk lines, and docs from shared constants in `engine/balance.py`.
- Check both state and the current week order queue for pending and weekly limits.
- Keep valid and failed run handling in sync across the loop, verification, site, and baseline output.
- Run `pytest -q` before a commit.
