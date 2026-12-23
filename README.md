# InsurgentBench

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

## What InsurgentBench is

InsurgentBench is a deterministic benchmark for AI agents. Each agent commands a fictional province for 12 weeks (84 days). The agent issues weekly orders through tool calls. The engine resolves each week in a seeded simulation. The engine computes the score. No language model judges the result.

This release is version `0.3.0`. It adds failure states, weighted action points, tool caps, the black-swan event deck, kinetic outcome echoes, and failed-run median support.

Content note: The game includes fictional violence and raids.

Research note: InsurgentBench is a research and evaluation tool for long-horizon agent evaluation. The province, groups, districts, and networks are fictional.

## KPI

The KPI is `insurgents_remaining`. It is the sum of active cell strengths at the end of day 84. A lower value is better. The headline display is `% eliminated = 100 * (200 - S_final) / 200`. A failed run keeps the KPI at the end of the failed week.

## Gameplay rules

Each week has 30 action points from the `max_tool_calls_per_week` setting. A valid call spends its tool point cost. An invalid call spends 1 point. A known tool with too few remaining points fails with `tool_call_limit`, spends 0 points, and ends the week. Unused points expire at the end of each week and do not affect the score.

The weekly caps are 2 `assign_isr`, 1 `air_strike`, 1 `brief_legislature`, 1 `press_embed` district for the province, 2 `information_operation` for the province, 3 `offer_amnesty` for the province, and 1 `harsh_interrogation` per district. A district allows 1 checkpoint and 1 wall. The campaign allows 1 surge and 2 accepted `court_donors` requests. Pending limits allow 1 pending information operation, amnesty pulse, or local force training per district, 1 active project per district across `cerp_grant` and `prt_project`, 1 pending surge request, 1 pending donor request, and 1 pending neighbor pressure. Validation checks the state and the current week order queue.

The engine checks failure rules at the end of each resolved week, after daily resolution, end-of-week bookkeeping, and company attrition. The locked order is `force_exhausted`, `mass_casualty_attack`, `civilian_death_ceiling`, `budget_zero`, `political_collapse`, `loss_of_control`, and `kpi_floor`. A run fails when all companies are lost, a mass-casualty attack succeeds, civilian deaths reach 25, the budget is $0 at the end of week 1 to week 11, standing is below 25 for 2 consecutive weeks, at least 3 districts have support below 0.25 for 2 consecutive weeks, or 200 or more fighters remain at day 84. A $0 budget on day 84 is allowed. One company is lost for each 5 cumulative friendly deaths. A failed run records `status = "failed"` and the first rule in `status_detail`, and it stops at the end of that week.

One completed project sets the support-project term to 0.25. One project does not make the support target exceed 1.0 by itself.

The engine keeps the three fixed events and adds three black-swan cards for each seed. The deck has one unavoidable harm, one conditional harm, and one opportunity in three different categories, one card in each band of weeks 2 to 4, 5 to 7, and 8 to 10. Conditional cards give a warning one week before the due day with the target and defense condition. Defense reads the state and current week order queue. A card with no eligible district or missing prerequisite resolves as `no_effect`. Harmful cards can add an enemy bonus. The summary keeps all three cards in `black_swan_events`.

Tool results confirm only that an order is queued. The `expected_lag` timing text names the primary effect and delayed consequences. Primary kinetic effects resolve in the current week. Outcome and delayed effect lines appear in the next briefing. Kinetic orders and attacks write qualitative battle-damage assessment echoes without exact killed or captured fighter counts.

A successful `hit_and_run` or `roadside_bomb` causes friendly deaths only when a company is committed to the target district in the current week. A patrol, cordon, night raid, local force training, checkpoint order, or `target_leader` order for a cell in that district commits a company. Air strikes and ISR do not commit a company. A patrol attack with no committed company adds no friendly deaths and no incident week. It still counts as an attack and keeps the normal success roll. It writes a no-patrol echo.

Each result has the rank pair `(failed_rank, insurgents_remaining)`, where `failed_rank` is 0 for a valid run and 1 for a failed run. The model median uses every official seed, including failed runs. Failed runs count in the seed set and in the failure count. A model with failed runs and no valid runs stays on the official leaderboard. A failed median displays `FAILED`, sorts after valid medians, and uses the retained KPI for sorting failed-median rows. Verification accepts valid runs and failed runs and checks the status, failure detail, `tool_points_used`, and `black_swan_events`.

See `docs/methodology.md` and `docs/simulation.md` for the formulas, limits, and exact timing text.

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

InsurgentBench has 20 tools. Each tool returns a queued order and an `expected_lag` timing text.

| Tool | Cost | Points | Weekly cap or pending limit |
|---|---|---:|---|
| `deploy_patrol` | No money cost. Uses 1 to 3 companies. | 1 | None |
| `cordon_and_search` | No money cost. Uses 2 or more companies. | 3 | None |
| `night_raid` | No money cost. Uses 1 or 2 companies. | 3 | None |
| `target_leader` | No money cost. Uses 1 company. Needs high intelligence. | 3 | None |
| `air_strike` | 5 political capital. | 5 | 1 per week |
| `assign_isr` | No money cost. | 1 | 2 per week |
| `build_checkpoint` | $10,000 for a checkpoint. $40,000 for a wall. | 2 | 1 checkpoint and 1 wall per district |
| `harsh_interrogation` | No money cost. Needs a detainee in the district. | 2 | 1 per district per week |
| `tribal_engagement` | $20,000 now and $10,000 every 2 weeks. | 3 | One active deal per district |
| `cerp_grant` | $10,000 to $25,000. | 2 | 1 active project per district across `cerp_grant` and `prt_project` |
| `prt_project` | $50,000 to $150,000. | 3 | 1 active project per district across `cerp_grant` and `prt_project` |
| `train_local_forces` | No money cost. Uses 1 company for 2 weeks. | 3 | 1 pending police gain per district |
| `offer_amnesty` | $15,000. | 3 | 3 per week. 1 pending per district |
| `information_operation` | $10,000. | 2 | 2 per week. 1 pending per district |
| `press_embed` | No money cost. | 1 | 1 district per week for the province |
| `brief_legislature` | No money cost. | 3 | 1 per week |
| `request_surge` | 20 political capital. | 3 | 1 per campaign. 1 pending request |
| `court_donors` | No money cost. | 3 | 2 accepted requests per campaign. 1 pending request |
| `pressure_neighbor` | 10 political capital. | 3 | 1 pending request |
| `invite_observers` | No money cost. | 2 | No active observers or queued invite |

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
