# Run configuration design

## Intent

Make model and harness settings tunable at run time. Users must test reasoning models and other providers without editing Python. Runs must remain reproducible from saved files.

## Goals

- Add an optional `--config PATH` flag to `insurgentbench run`.
- Accept one JSON object with model, harness, price, and request settings.
- Let explicit CLI flags override config values.
- Pass `extra_body` fields into provider request bodies.
- Record the effective settings in the session summary and transcript.
- Commit an example config file.

## Non-goals

- No separate environment-specific config directory.
- No automatic model discovery.
- No changes to engine rules or scoring.
- No storage of API keys in config files.

## Approaches

1. Add many new CLI flags. This works for simple values. It is clumsy for nested model options such as `reasoning`.
2. Use JSON config files with CLI overrides. This keeps per-model options readable and reproducible. Nested request options fit in `extra_body`.
3. Use environment variables for all settings. This hides settings from saved result files and is hard to review.

Approach 2 is selected.

## Design

The config accepts these keys:

- Run: `seeds`, `out`, `weights`.
- Provider: `provider`, `model`, `base_url`, `api_key_env`.
- Limits: `max_tokens`, `temperature`, `max_tool_calls_per_week`, `max_wall_seconds`, `coeff_scale`, `timeout`, `retries`, `retry_backoff`.
- Cost: `prices` with `input`, `output`, and `cache_read`.
- Provider payload: `extra_body`.

Config files accept `//` and `/* ... */` comments. Unknown keys and invalid types fail with a plain message. The CLI flags override config values. Defaults match current behavior. The example file lives at `configs/run.example.json`. It is one OpenAI-compatible template with comments for cloud APIs, local `llama.cpp`, native Anthropic, and the plain-JSON fallback.
