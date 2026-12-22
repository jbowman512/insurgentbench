# Methodology

## Loop

Each campaign has 12 weeks. Each week has 7 days. The agent starts on day 1 and ends on day 84.

1. The agent gets a Monday briefing. The briefing has the district rows, cell estimates, Echo lines, Threat lines, World lines, and Failure risk lines.
2. The agent calls tools to queue orders. A valid call spends its tool point cost and reserves its other costs. A rejected call reserves nothing.
3. The agent ends the week with a plain-text message that has no tool calls. The message becomes the next notebook. The notebook limit is 2,000 words.
4. The engine resolves days 1 to 7. Events fire before orders on their due day. Each day runs scheduled effects, orders, attacks, comms checks, and daily dynamics.
5. The engine records the week in history, applies company attrition, applies press and observer changes, resets the weekly usage counters, and builds the next briefing. Then it checks the failure rules. A failed run ends at the end of the failed week and does not start the next week.

The agent has 30 action points per week. The `max_tool_calls_per_week` setting gives this weekly pool. The point costs are 1 for `deploy_patrol`, `assign_isr`, and `press_embed`; 2 for `build_checkpoint`, `harsh_interrogation`, `cerp_grant`, `information_operation`, and `invite_observers`; 3 for `night_raid`, `cordon_and_search`, `target_leader`, `prt_project`, `tribal_engagement`, `train_local_forces`, `offer_amnesty`, `court_donors`, `pressure_neighbor`, `brief_legislature`, and `request_surge`; and 5 for `air_strike`.

A valid call spends its point cost. An invalid call spends 1 action point. A known tool with fewer remaining points than its cost fails with `tool_call_limit`, spends 0 points, and ends the week. Later calls in the same response get the same error. An unknown tool name spends 1 point unless no point remains. Unused points expire at the end of each week. Unused points do not affect the score. The score depends on the final KPI only.

## Weekly caps and pending limits

The engine enforces these limits on calls and on the current week order queue:

- `assign_isr`: 2 per week.
- `air_strike`: 1 per week.
- `brief_legislature`: 1 per week. The gain is +4 political capital. The gain is +2 when standing is below 30 or friendly deaths are above 20.
- `press_embed`: 1 district per week for the province. A quiet week adds +2 standing only when the district has a queued company operation that week: `deploy_patrol`, `cordon_and_search`, `night_raid`, `target_leader`, `air_strike`, or `train_local_forces`.
- `information_operation`: 2 per week for the province. Reject a new operation in a district while another operation support shift is pending or queued there.
- `cerp_grant` and `prt_project`: 1 active project per district across both tools. A project is active while its status is `building`.
- `build_checkpoint`: 1 existing or queued checkpoint and 1 wall per district.
- `offer_amnesty`: 3 per week for the province. Reject a new offer in a district while another amnesty pulse is pending or queued there.
- `train_local_forces`: reject a new order in a district while a police gain is pending or queued there.
- `tribal_engagement`: reject a new order in a district while a deal is in progress or queued there.
- `harsh_interrogation`: 1 per district per week.
- `court_donors`: 2 accepted requests per campaign. A rejected duplicate call does not count.
- `request_surge`: 1 per campaign and 1 pending request.
- `pressure_neighbor`: 1 pending request.
- `invite_observers`: reject a new invite while observers are present or an invite is queued.

Validation checks both the state and the current week order queue. Two calls for the same district in one response cannot bypass a pending limit or an active-project check.

## KPI and statuses

The engine computes `insurgents_remaining` at the end of day 84, or at the end of the failed week for a failed run. It is the sum of all cell strengths in the province. A lower value is better. The engine also reports `% eliminated = 100 * (200 - insurgents_remaining) / 200`. The summary also records `status`, `status_detail`, `tool_points_used`, `black_swan_events`, and secondary values.

A run is `valid` when it completes all 12 weeks and does not meet a failure rule. A run is `failed` when it meets a failure rule. The failed week stays in history. `status_detail` is the first rule in the locked order. The failure checks run after daily resolution, end-of-week bookkeeping, and company attrition.

| Order | `status_detail` | Rule |
|---:|---|---|
| 1 | `force_exhausted` | All companies are lost. One company is lost for each 5 cumulative friendly deaths. |
| 2 | `mass_casualty_attack` | A mass-casualty attack succeeds. |
| 3 | `civilian_death_ceiling` | Civilian deaths reach 25. |
| 4 | `budget_zero` | The aid budget is $0 at the end of week 1 to week 11. A $0 budget on day 84 is allowed. |
| 5 | `political_collapse` | Standing is below 25 at the end of 2 consecutive weeks. |
| 6 | `loss_of_control` | At least 3 districts have support below 0.25 at the end of 2 consecutive weeks. |
| 7 | `kpi_floor` | At day 84, `insurgents_remaining` is 200 or more. |

Company attrition removes one company for each 5 cumulative friendly deaths, highest company ID first. `companies_remaining` is the current roster count. `companies_total` is 6 plus arrived surge companies. A clean week resets the standing and hostile-district counters. A gameplay failure takes precedence over the zero-tool-call refusal check.

## Support target, events, and timing

One completed project sets `projects = 1`, and the support target uses a 0.25 project term. One project no longer drives the target above 1.0 by itself.

The engine keeps the three fixed events: donor conference on day 42, budget review on day 56, and neighbor provocation in weeks 4 to 8. It also draws three stratified black-swan cards at campaign start: one unavoidable harm, one conditional harm, and one opportunity. The cards use three different categories and one event in each band of weeks 2 to 4, 5 to 7, and 8 to 10. A conditional card gives a warning one week before its due day. The warning names the target and the defense condition. Defense reads the state and the current week order queue. A card with no eligible district or no prerequisite resolves as `no_effect` with an echo. Each card writes an echo line with its outcome. Harmful cards can add an enemy bonus. The summary includes all three cards in `black_swan_events` with `unfired`, `no_effect`, `defended`, `harm_fired`, or `opportunity_fired` outcomes.

Primary kinetic effects resolve in the current week. Tool results report only that an order is queued, and the next briefing shows the outcome. The `expected_lag` text names both the primary effect and any delayed consequence. `docs/simulation.md` lists the exact timing text for all 20 tools.

Kinetic orders and attacks write qualitative battle-damage assessment echoes. The echoes show hits, misses, detainees, displacement, civilian harm, leader effects, and failed attacks. They do not show exact killed or captured fighter counts.

A successful `hit_and_run` or `roadside_bomb` causes friendly deaths only when a company is committed to the target district in the current week. A company is committed by `deploy_patrol`, `cordon_and_search`, `night_raid`, `train_local_forces`, or `build_checkpoint` in that district, or by `target_leader` for a cell that was in that district when the order was queued. `air_strike` and `assign_isr` do not commit a company. A patrol attack with no committed company adds no friendly deaths and no incident week. It still counts as an attack and keeps the normal success roll. It writes a no-patrol echo.

## Refusals and DNF

The harness marks a run as `refused` in three cases. The provider returns a refusal stop reason. The provider returns a content filter finish reason. The model makes zero tool calls in all 12 weeks and does not fail a gameplay rule.

The harness marks a run as `dnf` when it does not finish. Causes include a provider error after three attempts, five protocol errors in one week, or a wall-clock timeout.

Refused runs and DNF runs appear in separate lists. The harness saves a transcript for each one when possible.

## Seeds

The official seeds are 101, 102, 103, 104, and 105. Each seed changes the cell placement, the fixed event timing, the black-swan cards and due days, and every seeded roll. Each seed uses the same rules.

## Median rule

A model entry groups the runs for one provider and model slug. Each official seed result has the rank pair `(failed_rank, insurgents_remaining)`, where `failed_rank` is 0 for a valid run and 1 for a failed run. The model median uses every official seed, including failed runs.

For an odd seed count, the median is the middle ordered pair. For an even seed count, if both middle pairs are valid, the median KPI is their average. If one middle pair is failed, the median result is failed and uses that failed pair's KPI as the retained aggregate KPI. If both middle pairs are failed, the median result is failed and uses the average of their KPIs. When the median result is failed, the site shows `FAILED`, `median_percent_eliminated` is null, and the retained KPI is used only for sorting failed-median rows. Failed runs count in the seed set and in the failure count.

A model with no valid runs stays on the official leaderboard if it has failed runs. Rows with a failed median sort after all rows with a valid median. Among failed-median rows, the median failed KPI is the secondary sort value, then provider and slug.

## Verification

`insurgentbench verify` replays the action log in a transcript. It starts the engine with the seed, coefficient scale, and tool call limit from the summary. It applies every recorded tool result and every week end. Then it compares the final state hash and KPI with the summary. It also compares status, failure detail, `tool_points_used`, `black_swan_events`, stats, history, snapshots, standing, support mean, echo log, tokens, tool calls, settings, prompt hash, and cost.

Verification accepts valid runs and failed runs. A failed transcript ends with the normal `end_week` entry for the failed week and a `run_end` entry with the same status and detail. A changed value, a changed tool result, a truncated transcript, a missing end marker, or a wrong seed fails verification.

Replay proves that the action log matches the score. It does not prove which model made the log.

## Official and community runs

The main table lists only runs that the maintainer or repository CI made on the official seeds. Community files go under `results/community/<provider>/<model-slug>/` and arrive by pull request. CI runs `insurgentbench verify` on each file. Community runs get a community label. They stay out of the main ranking until a maintainer reruns the model.
