# Run Configuration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add JSON run-config files with CLI overrides, provider request options, harness timeout/retry settings, and an example config.

**Architecture:** A new `agents/run_config.py` loads and validates one JSON object. `cli.py` merges config with explicit CLI flags, builds `RunSettings`, and passes new settings to providers and the loop. The summary and transcript save effective settings.

**Tech Stack:** Python 3.12, `json`, `argparse`, `pytest`.

**Spec:** `docs/superpowers/specs/2026-12-21-run-config-design.md`

## Global Constraints

- Runtime dependencies remain `httpx` and `jinja2`.
- User-facing docs and commit messages use Simplified Technical English.
- No file contains a home-directory path.
- Record effective settings in run files.
- Do not store API keys in config files.

## Review Focus

1. Config with unknown keys or wrong types returns a plain error, not a traceback.
2. CLI flags override matching config values.
3. `extra_body` reaches provider HTTP request bodies.
4. Existing CLI runs without `--config` keep current defaults.
5. Result verification accepts the new saved settings.

---

### Task 1: Config loader and harness options

**Files:**
- Create: `src/insurgentbench/agents/run_config.py`
- Modify: `src/insurgentbench/agents/loop.py`
- Modify: `src/insurgentbench/agents/providers.py`
- Test: `tests/agents/test_run_config.py`

**Interfaces:**
- Consumes: existing `RunSettings` and provider constructors.
- Produces: `load_run_config(path: Path) -> dict`; `RunSettings` fields `timeout: float = 120.0`, `retries: int = 3`, `retry_backoff: list[float] = [1.0, 2.0]`, `extra_body: dict = {}`; provider constructors accept `timeout` and `extra_body`.

- [ ] Write failing tests for valid config load, unknown key, invalid type, provider retries/backoff, `extra_body` in request body, and saved settings.
- [ ] Run tests and confirm failure.
- [ ] Implement loader validation and provider/loop changes.
- [ ] Run `pytest tests/agents/test_run_config.py -q` and full suite.
- [ ] Commit.

### Task 2: CLI config merge, example file, and docs

**Files:**
- Modify: `src/insurgentbench/cli.py`
- Modify: `src/insurgentbench/agents/run_config.py`
- Create: `configs/openrouter.example.json`
- Modify: `README.md`, `AGENTS.md`
- Test: `tests/test_cli_config.py`

**Interfaces:**
- Consumes: `load_run_config` and `RunSettings` from Task 1.
- Produces: `insurgentbench run --config PATH`; CLI flags override config; example template is valid JSON.

- [ ] Write failing tests for config-only run, CLI override, missing required model/provider, malformed config, and example config validity.
- [ ] Run tests and confirm failure.
- [ ] Implement CLI merge and argument defaults.
- [ ] Add example config and docs.
- [ ] Run STE linter and full suite.
- [ ] Commit.
