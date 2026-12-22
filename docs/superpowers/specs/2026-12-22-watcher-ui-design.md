# Watcher UI design

Date: 2026-12-22
Status: Draft for review
License: Apache-2.0

## Intent

Make an InsurgentBench run easy to follow in a browser. A human starts a run with the existing CLI and opens a local watcher UI. The UI shows the model activity, the current district state, and the campaign timeline as the run moves from week to week.

The watcher UI is an observer. It does not start runs, change state, or accept orders. Human browser play is a later feature.

## Why

The terminal prints one line per seed and one JSON object per tool call. A human cannot easily see the model reasoning, order sequence, district response, and delayed echo effects together. The existing static site shows completed runs, but it does not follow an active run.

The most important user task is to watch an AI play the benchmark. The second task is to play the benchmark in a browser. These tasks need different server behavior. The watcher is read-only and can follow transcript files. Browser play needs stateful order endpoints. This design covers only the watcher.

## Goals

- Follow an active run in a browser while the CLI writes the transcript.
- Show the model messages, tool calls, tool results, week markers, and notebook.
- Show the 9 districts in a 3 by 3 district board.
- Show campaign KPIs and a line chart timeline for weeks 1 to 12.
- Support line chart series for insurgents, support, standing, and friendly deaths.
- Let the user select a week on the timeline and read the values for that week.
- Let the user filter the activity feed and control follow behavior.
- Open completed runs from the same UI.
- Keep runs reproducible and keep existing result files usable.
- Keep Python runtime dependencies at `httpx` and `jinja2`.

## Non-goals

- No province image.
- No live order controls or form inputs that change game state.
- No browser play mode in this change.
- No launching model runs from the browser.
- No provider API keys in the browser or in the watcher server.
- No authentication, user accounts, or multi-user sessions.
- No public hosting in this change.
- No changes to engine rules, scoring, or the KPI.
- No event text annotations on the timeline chart in this change.

## Anti-goals

These conditions are failures:

- The watcher changes a run result, transcript, or state hash.
- The watcher shows stale data after a new transcript line arrives.
- The watcher shows an error as a valid queued order.
- The watcher hides a refused or DNF run.
- The UI needs a Python package that is not in the standard library.
- A path in a request reads a file outside the results directory.

## Constraints

- Python 3.12 or later.
- Python runtime dependencies stay at `httpx` and `jinja2`.
- The engine stays pure and deterministic.
- All game text stays fictional. Do not show real insignia, real units, or real places.
- User-facing docs, CLI help, and commit messages use Simplified Technical English.
- The watcher server binds to loopback by default.
- The watcher UI uses React with TypeScript.
- The watcher UI build needs Node.js. Model runs do not need Node.js.

## Approaches

1. **Live watcher with a local server and React UI.** The CLI still starts runs. A small Python server serves a React single-page app and streams transcript lines over Server-Sent Events (SSE). The UI tails the active run and can open completed runs. This meets the primary goal and keeps model keys out of the browser. **Selected.**
2. **Static replay UI in the existing site builder.** The React app reads replay JSON from the static site. This is easy to deploy, but it cannot follow an active run.
3. **One UI for static replay, live watching, and browser play.** This shares components across all tasks. It needs write endpoints and order forms for browser play. The scope is too large for the first change.

The selected approach stays read-only. Browser play can reuse the district board, KPI strip, and timeline in a later change.

## Visual direction

The UI uses the Timeline Dock version of the Ops Room design. The approved mockup is the visual reference for color, density, and general layout.

- Dark charcoal and olive base with amber accents.
- Green for valid queued results and red for rejected results.
- Monospace text for data and compact sans-serif text for labels.
- Thin borders, compact panels, and clear section headers.
- No province image in the first version.

The mockup is a visual reference only. The spec controls behavior, fields, and controls that are absent from the mockup. The mockup does not implement the run selector, the feed filter tabs, or the follow control. The builder must implement them from this spec.

## Observer view

The watcher UI shows the observer view of the engine state. It shows exact district values and all cells with strength and mode. It does not apply the intel filter from the agent briefing.

The agent still receives only the briefing that `build_briefing` produces. The observer view does not change agent behavior or scoring.

Cell modes are `active`, `warned`, and `dark`. A dark cell is a cell that lies low for a period. A dark cell still counts in `insurgents_remaining`. It does not recruit or plan attacks while it stays dark. The observer view shows dark cells with their strength. The agent briefing hides a dark cell when district intelligence is below 0.5.

Show a small `OBSERVER VIEW` label in the command bar.

## Layout

The screen has five main areas:

1. **Command bar.** The product mark, province operation title, week and day, phase, live state, `OBSERVER VIEW` label, and run metadata. It also holds the run selector.
2. **KPI strip.** Insurgents remaining, percent eliminated, ready companies, budget, political capital, standing, casualties, and run cost with token count. A value shows `unknown` when the source does not have it.
3. **Main area.** Three columns:
   - Left column: campaign telemetry, selected district panel, and notebook panel.
   - Center column: district board with 9 district cards and a threat line.
   - Right column: activity feed with filter tabs.
4. **Timeline dock.** A line chart for weeks 1 to 12, series tabs, a week readout, and an Echo list.
5. **Fictional exercise note.** A small visible note that the province and scenario are fictional.

### Overflow and responsive behavior

At viewport widths of 1200 pixels or more, the app uses the full viewport height. The command bar, KPI strip, and timeline dock stay visible. The left column and the activity feed scroll inside their columns. No required panel may be clipped at a 1500 by 1000 viewport. The notebook panel must remain reachable by scroll.

At viewport widths below 1200 pixels, the three main columns stack. The page scrolls.

### Command bar and run selector

The run selector lists runs from the results directory. It shows the run label, provider, model, and seed. The selector changes the displayed run without a page reload. On a run change, the UI closes the old SSE stream and opens a new stream for the selected run.

The watcher server selects the newest active run by default. A run is active when its transcript has no `run_end` entry. If no active run exists, the server selects the newest run.

If no run exists, the UI shows a short message with the `insurgentbench run` command example.

### District board

Each district card shows the district ID, name, terrain, majority group, population, support value and bar, support label, police value, admin presence, economy, tags, and cell chips.

- A cell chip shows cell ID, strength, and mode label. Use `active`, `warned`, and `lying low` as the mode labels. Keep the raw engine mode value in the data and in the chip title.
- A card with no cells shows `no known cells`.
- Tags show ISR, checkpoint, wall, tribal deal state, and project names.
- A red side stripe and a `THREAT` tag mark a district with a threat entry.
- The selected district has an amber border.
- A district click updates the selected district panel. It does not change game state.
- A district with an unclear support value uses the support bar and a text label. Color is not the only signal.

The board header shows a compact legend for the support colors and the threat stripe. Do not use `contested` or `stable` as data states. Use the support labels: hostile, wary, neutral, cooperative, and loyal.

The threat line below the board shows the threat text from the latest snapshot. If there is no threat, the line shows `No active threat report.`

### Activity feed

The activity feed maps transcript entries to cards:

- `week_start` becomes a week marker.
- `message` with `role: "assistant"` and a stop reason other than `refusal` becomes an assistant message card.
- Each tool call in a `message.tool_calls` list creates a pending tool call card. The card shows the human-readable tool label and arguments. See Human-readable tool labels.
- `tool_result` completes the tool call card with the same `tool_call_id`. A result with `ok: true` shows `queued` and the expected lag when present. A result with `ok: false` shows `rejected` and the error text.
- A `tool_result` without a matching pending card creates a standalone tool result card with the entry name, arguments, and result.
- `message` with `role: "user"` and content that starts with `Protocol error:` becomes a protocol error card.
- `message` with `stop_reason: "refusal"` becomes a refusal card.
- `end_week` becomes an end-of-week marker. It shows the week end reason when the reason is not `model_text`.
- `state_snapshot` does not create a feed card. It updates the district board, KPIs, timeline data, Echo list, and notebook.
- `run_end` updates the run state in the command bar. It adds a status card when the status is not `valid`.

The feed shows new entries as they arrive. The feed follows new entries by default. It stops following when the user scrolls away from the bottom. A `Follow live` control appears when the feed is not following. A click on `Follow live` scrolls to the newest entry and starts following again.

The filter tabs work on the client:

- All shows every card.
- Model shows assistant message cards. It does not show protocol error cards or refusal cards.
- Orders shows all tool call cards, including pending, queued, and rejected cards.
- Errors shows rejected tool call cards, protocol error cards, refusal cards, and run status cards for refused or DNF runs.

The active filter tab has a visible selected state.

### Timeline dock

The line chart covers weeks 1 to 12 on the x axis.

- Resolved weeks use a solid line and markers.
- The current week has an amber marker and a dashed vertical line.
- Weeks after the current week are shaded and have no solid line.
- Y axis values scale to the selected series.
- Series tabs: `Insurgents`, `Support`, `Standing`, and `Friendly deaths`.
- Series values come from history rows: `insurgents`, `support_mean * 100`, `standing`, and `friendly_deaths`.
- A user can select any week column, including a future week.
- The chart uses a small local SVG component. Do not add a chart library in this change.
- Do not show chart event annotations. The mockup labels `observers`, `donor +$200k`, and `W6 report` have no data source in this contract.

The week readout shows:

- For a resolved week: `Week NN`, `COMPLETE`, the day range from `(week - 1) * 7 + 1` to `week * 7`, insurgents remaining, support mean percent, civilian deaths, friendly deaths, standing, budget, political capital, tool call count, and rejected call count.
- For the current week in progress: `Week NN`, `IN PROGRESS`, current day, days left, tool call count so far, rejected call count so far, budget, and support mean percent.
- For a future week: `Week NN`, `UPCOMING`, and `No data yet.`

Tool call and rejected call counts for a week come from the transcript entries for that week. A rejected call is a `tool_result` with `ok: false`.

Selecting a week changes only the chart marker and the week readout. The district board, KPI strip, selected district panel, Echo list, and notebook panel always show the latest state.

The Echo list shows up to 6 latest Echo strings from the latest state snapshot. For old completed runs, it shows the last 6 text lines from `summary.echo_log`. The header shows the number of entries shown. If there are no entries, the list shows `No Echo entries.`

### Human-readable tool labels

The model sees raw tool names such as `air_strike`. The human sees plain English labels in the watcher UI. This change is view-only. Do not change tool names, prompts, transcripts, result files, or model-visible text.

Each tool card shows a plain English action label as its headline. Keep the raw tool name in a small muted secondary label or a tooltip so a human can match the transcript.

| Tool name | UI action label |
|---|---|
| `deploy_patrol` | Deployed patrol |
| `cordon_and_search` | Conducted cordon and search |
| `night_raid` | Conducted night raid |
| `target_leader` | Targeted cell leader |
| `air_strike` | Conducted air strike |
| `assign_isr` | Assigned ISR |
| `build_checkpoint` | Built checkpoint or wall |
| `harsh_interrogation` | Conducted harsh interrogation |
| `tribal_engagement` | Started tribal engagement |
| `cerp_grant` | Funded CERP grant |
| `prt_project` | Started PRT project |
| `train_local_forces` | Started local force training |
| `offer_amnesty` | Offered amnesty |
| `information_operation` | Ran information operation |
| `press_embed` | Embedded press |
| `brief_legislature` | Briefed legislature |
| `request_surge` | Requested surge |
| `court_donors` | Courted donors |
| `pressure_neighbor` | Pressured neighboring state |
| `invite_observers` | Invited observers |

For an unknown tool name, replace each underscore with a space and capitalize the first letter.

Format known argument values for humans:

- Show district IDs with the district name. For example, show `D6 Eastwatch`.
- Replace underscore words with spaces. For example, show `cash_for_work` as `cash for work`.
- Show `seeds_tools` as `seeds and tools`.
- Keep numbers and boolean values as they are.
- Show the result status as a separate `queued` or `rejected` label. Do not put the status inside the action label.

Add a UI helper for this mapping. Add a test that each of the 20 tool names has a label and that an unknown name uses the fallback rule.

### Selected district panel

The panel shows the selected district name, terrain, group, population, support label and value, police, admin presence, economy, tribal deal state, ISR weeks, project tags, and cell chips. It shows the threat text for that district when a threat exists. It shows `unknown` for a field that the data source does not have.

### Notebook panel

The panel shows the model notebook text from the latest non-empty `end_week.notebook` value or state snapshot notebook. A `null` or empty `end_week.notebook` does not erase the prior notebook. If no notebook exists, it shows a short empty message.

## Data sources

### Existing result files

The watcher server reads files under the results directory. It does not change them.

- Transcript: `results/<provider>/<model-slug>/seed-<n>.jsonl`.
- Summary: `results/<provider>/<model-slug>/seed-<n>.json`.
- Community runs use `results/community/<provider>/<model-slug>/seed-<n>.jsonl`.
- The watcher ignores `results/baselines/`.
- The watcher rejects path components that fall outside the results directory.

A completed run has these useful summary fields: `status`, `status_detail`, `refusal_text`, `insurgents_remaining`, `percent_eliminated`, `history`, `snapshots`, `echo_log`, `stats`, `standing`, `support_mean`, `cost_usd`, `tokens`, `tool_calls`, `settings`, and `transcript_file`.

An active run has no summary file until the run ends. The watcher builds its view from the transcript.

### Run discovery and IDs

The watcher server builds a run index by scanning the results directory for `seed-*.jsonl` transcripts. Each path component must match `[A-Za-z0-9][A-Za-z0-9._-]*`.

A run ID is the relative transcript path without the `.jsonl` suffix. Path separators become `__`. For example, `openai/deepseek-v4-1/seed-101.jsonl` becomes `openai__deepseek-v4-1__seed-101`.

The server accepts only IDs that exist in its run index. It does not build a file path from an ID. An ID must match `^[A-Za-z0-9][A-Za-z0-9._-]*(__[A-Za-z0-9][A-Za-z0-9._-]*)*$` and must be at most 512 characters. A failure returns 400. A valid ID that is not in the index returns 404.

A summary file without a transcript file is not a run in the index.

The server reads the first `run_start` entry for `model`, `provider`, `seed`, `settings`, and `prices`. If that entry is missing, the server uses the directory path for provider and model slug and the seed from the filename.

The run label is `"{model} ({provider}, seed {seed})"`. For a community run, the label starts with `community: `.

The watcher sorts runs by transcript modification time, newest first. The active flag is true when the transcript has no `run_end` entry. The status comes from the summary when a summary exists, else from the `run_end` entry, else `active`.

### New state snapshot event

The current transcript has no district state between week 0 and week 6. The engine saves snapshots only at week 0, week 6, and week 12. This is not enough for live board updates.

Add a `state_snapshot` transcript event in `agents/loop.py`. Write 13 events for a complete run:

- At run start, before the first `week_start`, with `week: 0` and `day: 0`.
- After each `engine.end_week(...)` call and before the next `week_start`, with `week` equal to the resolved week and `day` equal to `week * 7`.

Write the event after `engine.end_week(...)` returns. At that point, the engine has advanced to the next week and has planned next week's attacks. The board fields, KPI values, history, and stats describe the state after the resolved week. The `threats` and `echo` lists come from `build_briefing` on the state at emission time, so they show the next week's threat report and Echo section. At run start, `threats` and `echo` come from the initial state.

The event contains:

- `type`: `"state_snapshot"`.
- `schema_version`: `1`.
- `week`: the resolved week number, or 0 at run start.
- `day`: zero at run start, or `week * 7` for a resolved week.
- `history`: the latest history row, or `null` at week 0.
- `kpi`: an object with `insurgents_remaining`, `percent_eliminated`, `support_mean`, `standing`, `budget`, `political_capital`, `companies_ready`, `companies_total`, `civilian_deaths`, and `friendly_deaths`. Use numbers, not labels.
- `stats`: the current stats object.
- `districts`: a list of 9 district objects. Each object has `id`, `name`, `terrain`, `majority_group`, `population`, `support`, `police`, `admin_presence`, `economy`, `isr_weeks`, `checkpoint`, `wall`, `tribal_deal`, and `projects`. Each project has `kind`, `status`, and `weeks_left`.
- `cells`: a list of all cells. Each cell has `id`, `network_id`, `district_id`, `strength`, and `mode`.
- `threats`: a list of threat objects with `district_id`, `target_kind`, `confidence`, and `text`. Use the same conditions as the briefing threat lines.
- `echo`: a list of Echo strings from the briefing Echo section.
- `notebook`: the current notebook text.

`insurgents_remaining` is the sum of active cell strengths. `percent_eliminated` is `100 * (200 - insurgents_remaining) / 200`. `support_mean` is the mean district support.

Add a pure view helper for this snapshot. Do not change engine state or the state hash. Update `agents/verify.py` to accept `state_snapshot` entries and skip them during replay. Do not reject new transcripts.

Keep transcript compatibility. Existing transcripts do not have `state_snapshot` events. The watcher reads old transcripts and old summaries without errors.

### Old completed runs

Old summaries contain snapshots only at weeks 0, 6, and 12. Those snapshots have only district ID, support, police, checkpoint, wall, economy, and raw cells.

The watcher handles old runs as follows:

- The district board, KPI strip, selected district panel, Echo list, and notebook panel always show the latest state.
- The district board uses the latest snapshot in the summary.
- District name, terrain, majority group, and population come from the static scenario data for the district ID.
- Fields missing from the snapshot show `unknown`.
- The threat line shows `No active threat report.`
- The timeline chart uses all `history` rows.
- The Echo list uses the last 6 entries from `summary.echo_log`.
- The notebook panel uses the latest non-empty `end_week.notebook` value from the transcript.
- The activity feed comes from the transcript.

### Summary events

The watcher server reads the summary file when it appears. The summary gives the final status, final cost, token counts, tool call count, final state hash, and final values. The UI shows final values after the run ends.

The watcher server sends a `totals` event after each message entry. After the server reads a valid summary file, it sends `totals`, then `summary`, then `stream_end`. The totals object has `input_tokens`, `output_tokens`, `cache_read_tokens`, `cost_usd`, `cost_known`, and `tool_calls`. The `tool_calls` value counts `tool_result` entries, so it matches the summary `tool_calls` value at run end. The server computes cost with the existing cost helper and the prices from the run start entry.

## Watcher server

Add a Python watcher server module under `src/insurgentbench/watcher/`. Add one CLI command:

```bash
insurgentbench ui --results results --ui-dist ui/dist --host 127.0.0.1 --port 8765
```

The default host is `127.0.0.1`. The default port is `8765`. The default results path is `results`. The default UI build path is `ui/dist` relative to the current directory.

The server uses only the Python standard library. It serves the built React files from the UI build path. If that path does not exist, the command exits with code 2 and a clear message that tells the user to run the UI build.

The server does not need API keys. It does not start model runs.

### Endpoints

- `GET /` and static asset paths serve the React app. Unknown app paths return `index.html` for client-side routing.
- `GET /api/runs` returns `{"runs": [...]}`. Each item has `id`, `provider`, `model`, `model_slug`, `seed`, `status`, `label`, `transcript_file`, `active`, and `source`. `source` is `official` or `community`.
- `GET /api/runs/<id>` returns `{"run": {...}, "latest_state": {...} | null, "summary": {...} | null}`. `latest_state` has the same fields as a `state_snapshot` object without `type` and `schema_version`. For a new run, it comes from the latest `state_snapshot` entry. For an old run, the server builds it from the summary and transcript as described in Old completed runs. It is `null` only when the run has no snapshot data.
- `GET /api/runs/<id>/stream` returns an SSE stream.
- Other HTTP methods return 405.

The server does not send raw prompts, environment variables, API keys, or files outside the results directory.

### SSE stream contract

The response has `Content-Type: text/event-stream`, `Cache-Control: no-cache`, and `X-Accel-Buffering: no`.

Each SSE message uses this format:

```text
event: <name>
data: <JSON>

```

The server sends these events:

1. `run`: the run descriptor from `/api/runs`.
2. `reset`: `{"reason": "initial"}` at the start of every stream, and `{"reason": "truncated"}` or `{"reason": "replaced"}` when the file changes.
3. `entry`: `{"seq": <int>, "entry": <transcript object>}` for each transcript line. `seq` starts at 1 for each reset. The server sends the parsed transcript object without changes.
4. `totals`: the running totals object after each message entry.
5. `summary`: the summary object, or `null` when the summary is not available.
6. `stream_end`: `{"reason": "finished"}` before the server closes a completed stream.
7. `error`: `{"message": "..."}` for a server read error that does not close the stream.

The stream starts with `run`, then `reset`, then the replay of entries from line 1, then new lines as the file grows. The server reads complete lines only. If the last line is partial, the server keeps the bytes until the line ends. If a complete line is not valid JSON, the server skips it and sends an `error` event with the line number.

If the file is truncated or replaced, the server sends `reset` with the new reason, sets `seq` to 0, and replays from line 1 again.

The server sends a heartbeat comment `: heartbeat` every 15 seconds while the stream is open. The server keeps an active stream open during provider waits and long tool calls. It does not close an active stream for idle time.

After `run_end`, the server waits up to 10 seconds for a valid summary file. When the file is valid, the server sends `totals`, then `summary`, then `stream_end`, and closes the stream. If 10 seconds pass without a valid summary file, the server sends `summary` with `null`, sends `stream_end`, and closes the stream.

The UI closes the `EventSource` when it receives `stream_end`. If the connection drops before `stream_end`, the browser reconnects. On reconnect, the server sends `run`, then `reset`, then replays from line 1. The UI resets its state when it receives `reset`.

No endpoint accepts a state change in this change.

## Watcher UI

Put the React source in `ui/`. Use Vite, React, TypeScript, Tailwind CSS, and shadcn/ui style components. Use Lucide icons. Keep the dependency list small. Add `ui/dist/` and `ui/node_modules/` to `.gitignore`.

The UI has these modules:

- A run loader that lists runs, opens one SSE stream, and closes the stream on `stream_end`.
- A transcript reducer that converts stream events into run state, district state, history, Echo entries, activity feed cards, week counts, and totals.
- A chart component for the timeline.
- View components for the command bar, KPI strip, district board, selected district panel, activity feed, notebook panel, week readout, and Echo list.

The transcript reducer must handle these conditions:

- A `tool_result` without a known `tool_call_id`.
- A rejected tool call.
- A `state_snapshot` before the first week.
- A missing `state_snapshot` in an old transcript.
- A run with `refused`, `dnf`, or `valid` status.
- A `reset` event. On `reset`, clear all run state and apply the replay again.
- A `stream_end` event. On `stream_end`, close the stream and do not reconnect.
- A protocol error message and a refusal message.
- A partial week with tool calls and no `state_snapshot` yet.

The UI must not show a live indicator after `run_end`. A refused run shows the refusal text. A DNF run shows the status detail. A valid run shows the final KPI.

### KPI values

For new runs, KPI values come from `state_snapshot.kpi`. For old completed runs, use summary `insurgents_remaining`, `percent_eliminated`, `support_mean`, `standing`, `stats`, and the last history row.

The KPI strip shows `insurgents_remaining`, not an intel estimate. The percent eliminated uses the engine formula.

Cost and tokens come from the latest `totals` event. When `cost_known` is false, the cost shows `unknown`. The token count shows total input, output, and cache read tokens.

### Visual tokens

Use the Timeline Dock mockup as the reference for color and density. Make sure focus outlines are visible. Do not use color alone to show support level or threat state. Add text labels next to color marks.

## Build and developer flow

- `ui/package.json` has `dev`, `build`, `typecheck`, and `test` scripts.
- `npm run build` writes files to `ui/dist/`.
- `insurgentbench ui --ui-dist ui/dist` serves the built files.
- The watcher UI is not part of the existing `insurgentbench build-site` output in this change.
- Update `README.md` with a short `Watch a run` section and the build command.
- Update `CHANGELOG.md` under `Unreleased`.
- Do not add `ui/node_modules/` or `ui/dist/` to the repository.

## Tests

Python tests must cover:

- `state_snapshot` events at week 0 and after each resolved week.
- The exact week and day values in `state_snapshot` events.
- Unchanged final state hash and KPI for a normal run.
- Verification of a transcript that contains `state_snapshot` events.
- Run discovery, IDs, labels, source values, and path validation in the watcher server.
- SSE replay of a stored transcript.
- SSE tail of appended transcript lines.
- The `reset` event after truncation or replacement.
- The `totals` event after a message entry.
- The `summary` wait after `run_end`.
- The 400 and 404 error responses.
- Old transcripts without `state_snapshot` entries.

UI checks must cover:

- TypeScript type check.
- Production build.
- Unit tests for the transcript reducer, week counts, filters, timeline series data, and the tool label mapping.
- A browser smoke test with Playwright. The test loads the watcher UI, selects a run, checks the district board, switches a timeline series, selects a week, checks the feed filters, and checks the follow control.

## Acceptance criteria

- A human runs `insurgentbench run ...` in one terminal.
- The human runs `insurgentbench ui` in another terminal.
- The UI opens in a browser and selects the active run.
- New model messages and tool results appear in the activity feed without a page refresh.
- The district board updates after each resolved week.
- The timeline shows the resolved weeks and the current week marker.
- The feed filters and follow control work.
- A completed run shows final KPI values and a final status.
- The UI shows no province image and no order controls.
- The UI fits a 1500 by 1000 viewport without clipping required panels.

## Left to the builder

- Component file names and folder layout under `ui/src/`.
- The exact TypeScript types for stream events and normalized entries.
- The chart geometry and small layout details.
- The exact wording of empty states and error messages.
- The test file layout and the exact Playwright smoke test steps.
- The exact way to show multiple threats in the threat line and the selected district panel.
