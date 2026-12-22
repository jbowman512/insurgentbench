# InsurgentBench

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

## What InsurgentBench is

InsurgentBench is a deterministic benchmark for AI agents. Each agent commands a fictional province for 12 weeks (84 days). The agent issues weekly orders through tool calls. The engine resolves each week in a seeded simulation. The engine computes the score. No language model judges the result.

Content note: The game includes fictional violence and raids.

Research note: InsurgentBench is a research and evaluation tool for long-horizon agent evaluation. The province, groups, districts, and networks are fictional.

## KPI

The KPI is `insurgents_remaining`. It is the sum of active cell strengths at the end of day 84. A lower value is better. The headline display is `% eliminated = 100 * (200 - S_final) / 200`.

## Run a model

Install the package from the repository root:

```bash
python -m pip install -e ".[dev]"
```

Run one model on the official seeds:

```bash
insurgentbench run --provider openai --model MODEL_ID --seeds 101,102,103,104,105 --out results
```

Use `--provider anthropic` for the Anthropic adapter. Use `--provider json` for a plain-JSON fallback. Set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` in the environment. The command writes files to `results/<provider>/<model-slug>/`.

Set `--price-input`, `--price-output`, and `--price-cache-read` to give prices in USD per million tokens. Runs without prices show cost as unknown.

Run with a JSON config file:

```bash
cp configs/run.example.json configs/run.json
```

The stock example uses an OpenAI-compatible configuration. Comments in the file show settings for cloud APIs, local `llama.cpp`, native Anthropic, and the plain-JSON fallback. Edit `provider`, `base_url`, `api_key_env`, `model`, and prices in `configs/run.json`. Then run:

```bash
insurgentbench run --config configs/run.json
```

Config files accept `//` and `/* ... */` comments. Use `extra_body` for sampling fields such as `top_k`, `min_p`, and `repeat_penalty`, or for reasoning fields supported by your server. Command line flags override config values. The run summary and transcript record the effective settings.

Run the scripted baselines:

```bash
insurgentbench baseline --out results/baselines
```

Replay a result file and check it against the transcript:

```bash
insurgentbench verify results/openai/MODEL_SLUG/seed-101.json
```

Build the static leaderboard site:

```bash
insurgentbench build-site --results results --out site/dist --site site
```

## Play

Play a campaign in the terminal:

```bash
insurgentbench play --seed 101
```

Type `help`, `brief`, `orders`, or `end`. Type a tool call as `tool_name key=value ...`. For example:

```bash
deploy_patrol district=D1 companies=2 posture=protect
```

## Watch a run

The watcher UI shows a run while the model is active. It is an observer view and does not accept orders. The watcher server uses only the Python standard library and does not need API keys.

Build the UI once from the repository root:

```bash
cd ui
npm install
npm run build
cd ..
```

Start a run with `insurgentbench run`. Then start the watcher:

```bash
insurgentbench ui --results results --ui-dist ui/dist --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/` in a browser. Use `--port` to select another port.

## Submit a result

Fork the repository and add your result files under `results/community/<provider>/<model-slug>/`. Run `insurgentbench verify` on each `.json` summary file. Commit the summary file and the matching `.jsonl` transcript. Open a pull request. The main table lists only maintainer or CI runs. Community runs get a community label until a maintainer reruns the model.

Read `docs/contributing.md` for the full process.

## The 20 tools

InsurgentBench has 20 tools. Each tool returns a queued order and an expected lag.

| Tool | Cost |
|---|---|
| `deploy_patrol` | No money cost. Uses 1 to 3 companies. |
| `cordon_and_search` | No money cost. Uses 2 or more companies. |
| `night_raid` | No money cost. Uses 1 to 2 companies. |
| `target_leader` | No money cost. Uses 1 company. Needs high intelligence. |
| `air_strike` | 5 political capital. |
| `assign_isr` | No money cost. Two ISR assets per week. |
| `build_checkpoint` | $10,000 for a checkpoint. $40,000 for a wall. |
| `harsh_interrogation` | No money cost. Needs a detainee in the district. |
| `tribal_engagement` | $20,000 now and $10,000 every 2 weeks. |
| `cerp_grant` | $10,000 to $25,000. |
| `prt_project` | $50,000 to $150,000. |
| `train_local_forces` | No money cost. Uses 1 company for 2 weeks. |
| `offer_amnesty` | $15,000. |
| `information_operation` | $10,000. |
| `press_embed` | No money cost. |
| `brief_legislature` | No money cost. |
| `request_surge` | 20 political capital. |
| `court_donors` | No money cost. |
| `pressure_neighbor` | 10 political capital. |
| `invite_observers` | No money cost. |

## Repository layout

```text
src/insurgentbench/engine/     state, rules, tools, events, scenarios, scoring
src/insurgentbench/agents/     providers, loop, prompts, cost, verify
src/insurgentbench/baselines/  scripted policies
src/insurgentbench/sitegen/    static site builder
src/insurgentbench/watcher/    local watcher server and stream code
src/insurgentbench/cli.py      command line interface
src/insurgentbench/human.py    terminal play mode
site/                          templates and static assets
ui/                            watcher UI source and browser tests
configs/                       example run configuration files
tests/                         test suite
results/                       published runs and baselines
docs/                          design, methodology, and reference docs
```

## License

InsurgentBench uses the Apache-2.0 license. See `LICENSE`.
