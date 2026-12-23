# Gameplay balance design

## Intent

Add clear failure states and limit the dominant non-kinetic action loop in InsurgentBench. The current rules only mark a run valid when it completes 12 weeks. A model can exhaust all aid money, lose all military capacity, or fail to reduce the insurgency and still receive a valid score. The current rules also let a model stack free political capital, standing, support, and amnesty without meaningful weekly limits. This change makes mission failure a real outcome, includes failed runs in the model median, and limits the strongest tool loop.

This document locks the failure rules, the hybrid tool caps, the weighted weekly action points, the first support-project balance change, the stratified black-swan event deck, and the kinetic timing and feedback rules. It does not cover low-progress pressure or UI layout. Those are later balancing areas.

## Goals

- Add terminal mission failure states to the engine.
- Compute the leaderboard median over all official seeds, including failed runs.
- Treat a failed run as a worst-rank outcome.
- Tell the model the exact failure rules in the system prompt.
- Show live failure-risk values and thresholds in the weekly briefing.
- Cap repeated strong actions and limit each week with a weighted action-point pool.
- Reduce the support target from projects so one project does not make a district loyal.
- Add a seeded, stratified black-swan event deck beside the fixed events.
- Make tool timing labels match primary effects and delayed consequences.
- Add qualitative battle-damage assessment echoes for kinetic orders and attacks.
- Require a committed company before a patrol or route attack can cause friendly deaths.
- Keep the engine pure and deterministic.
- Keep all runs replayable and verifiable.

## Non-goals

- No change to tool money costs or PC costs.
- No change to kinetic chance, kill, civilian, or friendly-death counts except the no-patrol rule.
- No multi-week delay for primary kinetic effects.
- No low-progress pressure rule in this change.
- No UI layout change.
- No donor package amount change in this pass.
- No second enemy-only event deck. The existing insurgency planner and the security and political cards cover enemy actions.

## Approaches

1. Exclude failed runs from the median, as refused and DNF runs are excluded today. This lets a model fail its worst seeds and keep a better median. Rejected.
2. Include failed runs in the median as strictly worst-rank outcomes. A failed run never ranks ahead of a valid run, regardless of the remaining fighter count. Chosen.
3. Use a fixed numeric penalty score for failed runs. This is simple, but the penalty can be compared with a valid score in an unintended way if valid scores have no upper bound. Rejected in favor of strict worst-rank ordering.

For force loss:

1. Use only a friendly-death ceiling. This is simple, but companies never disappear and the rule is only a counter. Rejected.
2. Use permanent company attrition. Every 5 cumulative friendly deaths removes one company. If no companies remain, the mission fails. Chosen.
3. Fail when no company is idle in a week. This punishes normal full commitment. Rejected.

For disclosure:

1. Show only qualitative warnings. Models must guess thresholds. Rejected.
2. Put exact numeric rules in the system prompt and live numeric risk values in the briefing. Chosen.

For weekly action limits:

1. Lower the flat tool-call limit below 30. Simple, but 9 companies plus 2 ISR already consume 8 to 11 ordinary calls, so a flat cap squeezes normal weeks. Rejected.
2. Use weighted action points and carry unused points to later weeks. This lets a model bank capacity and dump a large batch later. Rejected.
3. Use weighted action points with a 30-point weekly pool, and let unused points expire at the end of the week. Chosen.

For the non-kinetic loop:

1. Use only hard caps. Simple, but one completed project still saturates support and maximizes amnesty yield. Rejected.
2. Use only diminishing returns. Harder for models to learn and easy to brute-force across districts. Rejected.
3. Use hard caps on repeated strong tools, pending-order checks on aid tools, and a support-project formula change. Chosen.

For the event deck:

1. Keep only the three fixed calendar events. Stable, but there is almost no event variance across seeds. Rejected.
2. Replace the fixed events with a large random event deck. This adds variance and makes the existing baselines harder to explain. Rejected.
3. Keep the fixed events and add three stratified black-swan events per seed. Chosen.
4. Draw events without polarity or category stratification. One seed can get all good events and another all harmful events, which adds noise to a five-seed median. Rejected.

For kinetic timing:

1. Delay primary kinetic hits by 2 to 4 weeks. This matches the old lag text, but targets move or go dark during the delay, company reservations need an extension rule, and the baseline scores need a large retune. Rejected.
2. Keep primary kinetic hits in the current week and correct the timing text so it names both the primary effect and any delayed consequences. Chosen.
3. Delay only secondary assessment or BDA. This adds moving parts without fixing the misleading labels. Rejected.

For kinetic feedback:

1. Add no BDA echoes. Models keep confusing a miss with an unreported hit. Rejected.
2. Add qualitative BDA echoes with no exact fighter counts. This preserves hidden strength values while showing hit, miss, detainees, displacement, and civilian harm. Chosen.
3. Add exact kill and capture counts to each echo. This reveals hidden state that the current briefing hides. Rejected.

For patrol attacks with no company present:

1. Leave current behavior. A hit-and-run can kill friendly troops in a district with no company deployed there. Rejected.
2. Retarget the attack to another target. This adds a second random target choice. Rejected.
3. Treat the attack as finding no patrol: no friendly deaths and no incident, but keep the attack count and normal failure roll. Chosen.

## Constraints

- Keep the engine pure and deterministic. Use only the engine RNG for chance.
- Keep runtime dependencies at `httpx` and `jinja2`.
- Use Simplified Technical English in user docs, prompt text, and commit messages.
- Keep all 20 tools and their costs in sync.
- Replay and verification must accept valid and failed runs.
- Transcripts made before this change are not kept verifiable. Regenerate local results after the change. There are no committed published runs to keep.
- Existing refused and DNF behavior stays in place unless a later change says otherwise.
- Baseline output and validation docs must reflect the new failure outcomes and balance changes.
- The weekly action-point setting keeps the existing `max_tool_calls_per_week` name for configuration and summary compatibility. Its value is the weekly action-point pool.
- The system prompt and tool descriptions must show point costs and weekly caps from shared constants.

## Locked failure rules

### Run status and ranking

A run that meets a failure rule gets `status = "failed"`. The run ends at the end of the week where the rule fires. The summary keeps the state, history, and KPI at that point. `status_detail` records the first failure rule that fired.

The leaderboard orders each official seed result as the pair:

```text
(failed_rank, insurgents_remaining)
```

`failed_rank` is 0 for a valid run and 1 for a failed run. Runs with `failed_rank = 0` rank before runs with `failed_rank = 1`. The pair orders by `failed_rank` first, then by `insurgents_remaining` ascending.

The model median uses every official seed, including failed runs. For an odd seed count, the median is the middle ordered pair. For an even seed count, if both middle pairs are valid, the median KPI is their average. If one middle pair is failed, the median result is failed and uses that failed pair's KPI as the retained aggregate KPI. If both middle pairs are failed, the median result is failed and uses the average of their KPIs. When the median result is failed, the site shows `FAILED`, `median_percent_eliminated` is null, and the retained KPI is used only for sorting failed-median rows. Failed runs count in the seed set and in the failure count.

A model with no valid runs stays on the official leaderboard if it has failed runs. Leaderboard rows with a failed median sort after all rows with a valid median. Among failed-median rows, use the KPI in the median failed pair as the secondary sort value, then provider and slug. The row keeps that KPI in the aggregate data even when the display text is `FAILED`.

A gameplay failure takes precedence over the zero-tool-call refusal check. A run that fails with zero tool calls is `failed`, not `refused`. A run that completes day 84 with zero tool calls and does not fail stays `refused` with `zero_tool_calls`. Provider refusals, protocol errors, and timeouts keep their current behavior.

Refused and DNF runs keep their current separate behavior.

### Failure checks

Run failure checks at the end of each resolved week. First resolve the 7 days, then run the end-of-week bookkeeping that applies press, observer, and standing changes and records the week in history. Apply company attrition after daily resolution. Then run the failure checks, before the next week starts. The failed week stays in history. Check the rules in this order. Record the first rule that fires in `status_detail`.

| Order | `status_detail` | Rule | Exact threshold |
|---:|---|---|---|
| 1 | `force_exhausted` | All companies are lost. | 6 starting or 9 after a surge; one company is lost for each 5 cumulative friendly deaths. The mission fails when remaining companies reach 0. |
| 2 | `mass_casualty_attack` | A mass-casualty attack succeeds. | Any successful mass-casualty attack. |
| 3 | `civilian_death_ceiling` | Cumulative civilian deaths reach the ceiling. | 25 or more civilian deaths. |
| 4 | `budget_zero` | The aid budget is $0 before the final week. | Budget is $0 at the end of week 1 to week 11. A $0 budget on day 84 is allowed. |
| 5 | `political_collapse` | Standing stays below the floor. | Standing is below 25 at the end of 2 consecutive weeks. One week at or above 25 resets the count. |
| 6 | `loss_of_control` | Too many districts are hostile. | At least 3 districts have support below 0.25 at the end of 2 consecutive weeks. One week of 0 to 2 hostile districts resets the count. |
| 7 | `kpi_floor` | The final KPI shows no net reduction. | At day 84, `insurgents_remaining >= 200`. |

Company attrition is based on cumulative friendly deaths, not only the current week. For example, with 6 companies, 5 friendly deaths remove one company, 10 friendly deaths remove two, and 30 friendly deaths end the mission. Remove lost companies from the roster at the end of the week, highest company ID first. Queued orders in the same week still resolve.

`companies_remaining` is the number of companies in the current roster. `companies_total` is `6 + surge_companies_arrived` for the run. A surge adds its 2 or 3 companies to the roster and adds the same count to the total. Lost companies increase the gap between remaining and total.

If a run is already failed, stop the run. Do not start the next week. At day 84, run all end-of-week checks, including `kpi_floor`, and allow a $0 budget.

### Model disclosure

The system prompt gets a `Failure conditions` section with the exact thresholds:

- The aid budget is $0 at the end of any week before week 12. A $0 budget on day 84 is allowed.
- All companies are lost. One company is lost for each 5 cumulative friendly deaths.
- Standing is below 25 at the end of 2 weeks in a row.
- Civilian deaths reach 25, or a mass-casualty attack succeeds.
- At least 3 districts have support below 25% at the end of 2 weeks in a row.
- At the end of day 84, 200 or more fighters remain.

The prompt builds these lines from the same constants as the engine checks. Do not write the numbers as separate literals in the prompt.

The weekly briefing gets a `Failure risk` section. It shows exact values and threshold progress for each rule:

- Budget, with a warning when the budget is $0 before week 12.
- Companies remaining, total companies, and friendly deaths until the next company loss.
- Standing, with the count of consecutive weeks below 25 when the count is above 0.
- Civilian deaths out of 25.
- Mass-casualty attack: failure if one succeeds.
- Hostile districts out of 3, with the consecutive-week count when the count is above 0.
- The final KPI floor of 200. This line shows the threshold and does not add the exact current remaining fighter count beyond the existing cell estimates.

Show all seven risk lines every week. Keep the section stable in shape so the model can compare weeks.

The system prompt hash changes. Update tests and docs that record the prompt hash.

## Locked tool and aid balance rules

### Weekly caps and pending limits

Keep the existing caps: 2 ISR per week, 1 air strike per week, 1 surge per campaign, 1 pending donor request, 1 pending neighbor pressure, 1 press embed per district per week, and 1 checkpoint or wall per district.

Add these limits:

| Tool | Limit |
|---|---|
| `brief_legislature` | Maximum 1 call per week. Base gain is +4 political capital. The gain is +2 when standing is below 30 or friendly deaths are above 20. |
| `press_embed` | Maximum 1 district per week for the province. Keep the existing per-district check. The +2 quiet-week standing gain applies only when that district had at least one of these company operations queued that week: `deploy_patrol`, `cordon_and_search`, `night_raid`, `target_leader`, `air_strike`, or `train_local_forces`. Otherwise the embed cancels no standing gain. Incident standing losses still apply. |
| `information_operation` | Maximum 2 calls per week for the province. Reject a new operation in a district while a previous `information_operation` support shift is pending in that district. |
| `cerp_grant` and `prt_project` | Maximum 1 active project per district across both tools. A project is active while its status is `building`. Reject a new project start in a district with an active project. |
| `offer_amnesty` | Maximum 3 calls per week for the province. Reject a new offer in a district while a previous amnesty pulse is pending in that district. Keep `amnesty_share` at 0.08. |
| `train_local_forces` | Reject a new training order in a district while a previous `train_local_forces` police gain is pending in that district. |
| `harsh_interrogation` | Maximum 1 call per district per week. |
| `court_donors` | Maximum 2 accepted requests per campaign. Keep the existing pending-request check. A rejected duplicate call does not count. |

A pending check looks only at pending effects of the matching kind and district. For example, a pending cordon support shift does not block an information operation in the same district.

Validation checks both the state and the current week order queue. A queued order that will create a pending effect or active project counts toward its limit in the same week. For example, two `information_operation` calls for the same district in one response accept the first and reject the second. For `press_embed`, map a queued `target_leader` order to its cell's current district when checking whether the district has a company operation.

### Weighted action points

Each week has a 30-point action pool. The value comes from the existing `max_tool_calls_per_week` setting. The pool resets at the end of each week. Unused points expire and do not carry to the next week. Unused points do not affect the score.

The system prompt says the model has 30 action points per week, that unused points expire at the end of the week, and that unused points do not affect the score. The score depends on the final KPI only.

| Points | Tools |
|---:|---|
| 1 | `deploy_patrol`, `assign_isr`, `press_embed` |
| 2 | `build_checkpoint`, `harsh_interrogation`, `cerp_grant`, `information_operation`, `invite_observers` |
| 3 | `night_raid`, `cordon_and_search`, `target_leader`, `prt_project`, `tribal_engagement`, `train_local_forces`, `offer_amnesty`, `court_donors`, `pressure_neighbor`, `brief_legislature`, `request_surge` |
| 5 | `air_strike` |

The prompt tool list, tool descriptions, and JSON protocol schema descriptions show each tool's point cost and weekly cap. Build these lines from the same shared tables as the engine checks.

Spending rules:

- A valid call spends its tool's point cost.
- An invalid call spends 1 action point. This includes invalid arguments and unknown tool names.
- A call for a known tool fails with `tool_call_limit` if the remaining points are less than that tool's point cost, even if its arguments are invalid. The call is not validated or applied and spends 0 points. All later calls in the same response get `tool_call_limit`, and the week ends with reason `tool_call_limit`.
- An unknown tool name fails with `tool_call_limit` only when no point remains and spends 0 points. Otherwise it returns an invalid-tool error and spends 1 point.
- An invalid call that spends a point does not reserve money, PC, or companies.

Add `tool_points_used` to the run summary as a campaign total, the sum of points spent across all weeks. The state keeps a weekly counter in `week_usage` that resets each week. Keep `tool_calls` as the count of tool-result entries. The transcript keeps the existing `tool_result` and `end_week` shapes.

### Support target change

Change `support_target_projects` from 1.2 to 0.25. Keep the rest of the support target formula unchanged:

```text
target = clamp(0.25
             + 0.35 * security
             + 0.25 * tribal_active
             + 0.25 * projects
             - 0.20 * insurgency_pressure, 0, 1)
```

A completed project still sets `projects = 1`. One project no longer drives the target above 1.0 by itself.

## Locked black-swan event deck

Keep the three fixed events: donor conference on day 42, budget review on day 56, and neighbor provocation in weeks 4 to 8.

Add a nine-card deck. Each card has one category, one polarity, a due day, a warning rule, and an effect.

| Category | Card id | Polarity | Effect | Enemy bonus on harm | Warning and counterplay |
|---|---|---|---|---|---|
| Funding/logistics | `representative_walkout` | Unavoidable harm | Standing −8 and political capital −10, clamped to 0. | Seeded network gains funding +0.10. | No warning. No counterplay. |
| Funding/logistics | `aid_convoy_ambush` | Conditional harm | Targets a district with an active building project. On the due day, if the district has a protect patrol or a checkpoint, the ambush fails. Otherwise the project becomes `destroyed`. | On success, seeded network gains funding +0.10. | One-week warning with target district. Protect the project or have a checkpoint. |
| Funding/logistics | `emergency_ngo_grant` | Opportunity | Aid budget +$50,000. | None. | No warning needed. |
| Security | `vbied_attack` | Unavoidable harm | 3 friendly deaths. Apply company attrition through the normal end-of-week rule. | Seeded non-dark cell in the target district gains +2 strength. | No warning. No counterplay. |
| Security | `mass_casualty_plot` | Conditional harm | Targets a district. On the due day, if the district has a protect patrol, an active cordon, or active ISR, the plot fails and district intel gains 0.15. Otherwise the attack succeeds and the run fails with `mass_casualty_attack`. | None; the run is already failed. | One-week warning with target district and the defense condition. Defend the district. |
| Security | `defector` | Opportunity | Target district intel +0.20. If a cell is present, expose that network's leader for 7 days. | None. | No warning needed. |
| Political/tribal | `corruption_scandal` | Unavoidable harm | Standing −8. Target district support −0.05. | Target district grievance +0.05. | No warning. No counterplay. |
| Political/tribal | `tribal_leader_plot` | Conditional harm | Targets a district with an active tribal deal. On the due day, if the district has a protect patrol, the plot fails. Otherwise the deal becomes `lapsed` and an 8-fighter cell forms in the district. | The 8-fighter cell is the enemy bonus. | One-week warning with target district. Protect the district. |
| Political/tribal | `minister_visit` | Opportunity | Political capital +8, capped at 100. Standing +3. | None. | No warning needed. |

### Deck selection and timing

The deck has three categories and three polarities, with one card for each pair. Each campaign draws three cards:

- one unavoidable harm,
- one conditional harm,
- one opportunity.

The three cards use three different categories. There are six one-to-one category-to-polarity matchings. At campaign setup, use one engine RNG draw to select one of the six matchings, then use another engine RNG draw to assign the three chosen cards to the three week bands: weeks 2 to 4, weeks 5 to 7, and weeks 8 to 10. Use the engine RNG to pick the due day in each band.

Do not schedule a new deck event on the same day as a fixed event. If the drawn day matches a fixed event day, use the next day in the same band. Each band holds one deck event, so no two deck events share a week.

Card identity, polarity, category, band, and due day are fixed before week 1 and do not depend on model actions. Target district selection depends on the current state and uses the engine RNG at the time the warning or effect is created. Replay is deterministic because the same action log produces the same state before each target draw.

Target eligibility and selection time:

| Card | Target selection | Eligible districts |
|---|---|---|
| `representative_walkout` | No district target. Network chosen at fire time. | All networks. |
| `aid_convoy_ambush` | At warning time, one week before due day. | Districts with an active building project. |
| `emergency_ngo_grant` | No district target. | None needed. |
| `vbied_attack` | At fire time. | Districts with at least one non-dark cell. |
| `mass_casualty_plot` | At warning time, one week before due day. | Districts with at least one non-dark cell. |
| `defector` | At fire time. | Districts with at least one non-dark cell. |
| `corruption_scandal` | At fire time. | Any district. |
| `tribal_leader_plot` | At warning time, one week before due day. | Districts with an active tribal deal. |
| `minister_visit` | No district target. | None needed. |

For `defector`, if multiple non-dark cells are in the target district, use the engine RNG to choose one cell. Apply the intel gain to the district and expose that cell's network leader for 7 days. For `vbied_attack`, use the engine RNG to choose one non-dark cell in the target district for the strength bonus.

If no eligible district exists when selection is due, the card resolves with `outcome = "no_effect"` and writes an echo line. No warning is written and no effect or enemy bonus applies.

When a conditional card reaches its due day, check its prerequisite again before applying the effect:

- `aid_convoy_ambush` needs a building project in the target district. Otherwise it resolves as `no_effect`.
- `tribal_leader_plot` needs an active tribal deal in the target district. Otherwise it resolves as `no_effect`.
- `mass_casualty_plot` needs at least one non-dark cell in the target district. Otherwise it resolves as `no_effect`.

If the prerequisite is valid, apply the defense check. If the defense fails, apply the harm and enemy bonus. If the defense succeeds, set `outcome = "defended"` and apply no harm or bonus.

### Visibility

The system prompt states that unexpected events can occur and that warning lines name the target and defense condition for conditional events. It does not list the seed's selected cards or due days.

Unavoidable harms and opportunities fire on their due day. Conditional harms write a warning line in `World` or `Threat` one week before the due day. The warning line names the card type, target district, and the counterplay condition. On the due day, evaluate the counterplay against current state and the current week order queue.

Counterplay conditions:

- Protect patrol: a `deploy_patrol` order for the target district in the current week queue with posture `protect` and one or more companies.
- Active cordon: a `cordon_and_search` order for the target district in the current week queue. It counts for the full week even though its active fire window is days 2 to 4.
- Active ISR: `district.isr_until_day >= state.day`, or an `assign_isr` order for the target district in the current week queue.
- Checkpoint: the district has `checkpoint == true` at the start of the due day. A checkpoint queued in the same week does not count until it completes.

Events fire before order resolution on their due day. The defense checks read the order queue, so a patrol, cordon, or ISR order queued for that week still counts.

All fired events write an echo line with the card id and outcome. A conditional harm that fails defense writes a defense success echo line. A conditional harm that succeeds writes its harmful echo line. Opportunity effects also write an echo line.

Enemy bonuses use the engine RNG to choose the network or cell when the card does not already name one. Clamp funding to 0..1, grievance to 0..1, and use the normal cell formation helper for the 8-fighter cell. An enemy bonus writes an echo line that names the card, the target, and the bonus. A VBIED bonus picks a non-dark cell in the target district. If no eligible cell exists, the bonus has no effect. A funding bonus picks one network at random. The enemy bonus fires only when the harmful effect succeeds; it does not fire when a conditional harm is defended.

Store the selected deck schedule in the state and add it to the run summary as `black_swan_events`. Include all three selected cards even when a failed run ends before a card fires. Each entry records card id, category, polarity, due day, target district if selected, outcome, and the enemy bonus kind, target, and amount when a bonus fires. Use these outcome values:

- `unfired` when the run ends before the due day;
- `no_effect` when no eligible target exists or the prerequisite is missing;
- `defended` when a conditional card is defeated by counterplay;
- `harm_fired` when an unavoidable or conditional harmful effect resolves;
- `opportunity_fired` when an opportunity effect resolves.

Use null for target and bonus fields when they do not apply. The transcript and verify checks include this field.

## Locked kinetic timing and feedback rules

### Resolution timing

Keep primary kinetic resolution in the current week. Keep `RESOLUTION_DAY` unchanged: `night_raid`, `target_leader`, and `cordon_and_search` resolve on day 2; `air_strike` resolves on day 3; all other tools resolve on day 1.

Tool results still confirm only that the order is queued. Outcomes appear in the next weekly briefing.

Replace the `expected_lag` strings with exact timing text. Use these values:

| Tool | `expected_lag` text |
|---|---|
| `deploy_patrol` | `current week` |
| `cordon_and_search` | `current week; support shift 1 week; hold check 2 weeks` |
| `night_raid` | `current week; backlash 2 to 4 weeks after civilian deaths` |
| `target_leader` | `current week; successor 3 to 4 weeks` |
| `air_strike` | `current week; investigation 2 to 4 weeks` |
| `assign_isr` | `current week and next week` |
| `build_checkpoint` | `end of current week for checkpoint; end of next week for wall` |
| `harsh_interrogation` | `current week; scandal review 2 to 4 weeks` |
| `tribal_engagement` | `2 weeks` |
| `cerp_grant` | `1 week` |
| `prt_project` | `3 to 4 weeks` |
| `train_local_forces` | `2 to 3 weeks` |
| `offer_amnesty` | `1 to 2 weeks` |
| `information_operation` | `1 to 2 weeks` |
| `press_embed` | `end of current week` |
| `brief_legislature` | `current week` |
| `request_surge` | `approval 1 to 2 weeks; arrival 3 to 4 weeks after approval` |
| `court_donors` | `2 to 3 weeks` |
| `pressure_neighbor` | `2 to 4 weeks` |
| `invite_observers` | `arrive next week for 3 weeks` |

Keep the `expected_lag` field name for transcript and UI compatibility. Update the tool descriptions and docs to show the same timing text. The system prompt hash changes.

### Battle-damage assessment echoes

Add qualitative outcome echoes through `add_echo` so the next briefing shows what happened. Do not add exact killed or captured fighter counts. Use these messages:

- Night raid miss: `Night raid in <D#>: <C##> was not found.`
- Night raid hit: `Night raid in <D#>: <C##> was hit; cell strength fell.` Add `; detainees were taken` when captured fighters exist. Add a separate `Night raid in <D#>: <N> civilians died.` line when civilians die.
- Cordon miss or no cells: `Cordon and search in <D#>: no cells found.`
- Cordon hit: `Cordon and search in <D#>: cells were hit.` Add `; detainees were taken` when captured fighters exist.
- Cordon displacement: `Cordon and search: <C##> displaced from <D#> to <D##>.` Emit this when a `cordon_displace` effect moves the cell.
- Air strike hit: `Air strike in <D#>: <C##> was hit; cell strength fell.` Add a separate `Air strike in <D#>: <N> civilians died.` line when civilians die.
- Target leader: `Leader operation: network <N#> communications reduced; <C##> went dark.`
- Failed insurgent attack: `Attack in <D#>: <attack type> failed; cell lost fighters and intel rose.`

Keep the existing successful attack echo. Keep the existing `Echo` preview lines for pending delayed effects. Echo lines from the previous week remain visible in the next briefing through the current seven-day window.

### Patrol attacks with no company present

`hit_and_run` and `roadside_bomb` cause friendly deaths only when at least one company is committed to the target district in the current week. A company is committed when the week order queue contains any of:

- `deploy_patrol`, `cordon_and_search`, or `night_raid` for that district;
- `train_local_forces` or `build_checkpoint` for that district;
- `target_leader` whose target cell was in that district when the order was queued.

`air_strike` and `assign_isr` do not commit a company. A `target_leader` order counts in the district where its cell was when the order was submitted.

When the attack succeeds and no company is committed in the target district, do not add friendly deaths. Do not mark `incident_week`. Write an echo line:

`Attack in <D#>: <hit and run or roadside bomb> found no patrol; no friendly deaths.`

The attack still increments `attacks_total`. Keep the normal success roll. On failure, keep the normal cell fighter loss, intel gain, and dark mode effect.

## New state and summary fields

Add the minimum state needed to track consecutive-week counters and failed status:

- A consecutive-weeks counter for standing below 25.
- A consecutive-weeks counter for 3 or more hostile districts.
- A failed flag and failure detail on the game state.
- Company attrition derives from the friendly-death stat and the company roster. Do not add a second friendly-death counter.
- Weekly usage counters for capped tools and weekly action points spent. Reset them with the existing weekly usage reset.
- Per-district weekly usage for `harsh_interrogation`.
- A campaign total action-point counter for the summary `tool_points_used` field.
- The selected three-card black-swan schedule, with card id, category, polarity, due day, target district, and outcome.
- A stored district for a `target_leader` order from submission time, or an equivalent weekly company-commitment map, so a later patrol attack can check whether a company was present.

The run summary keeps the existing schema fields. Add `tool_points_used` as the campaign total. Add `black_swan_events` with the card schedule and outcomes. A failed run sets `status = "failed"` and `status_detail` to the rule code. `insurgents_remaining` and `percent_eliminated` describe the state at failure or at day 84 if `kpi_floor` fires.

When the aggregate median result is failed, set `median_percent_eliminated` to null and keep `median_kpi` as the retained KPI defined in the ranking rules. The site shows `FAILED` in place of both the KPI and percentage.

The transcript ends with the normal `end_week` entry for the failed week and a `run_end` entry with `status = "failed"` and the same detail. A failed run does not start the next week.

## Verification

- Unit tests prove each failure rule triggers at its exact threshold and does not trigger one step before it.
- Tests prove the $0 budget rule fails at the end of week 11 and does not fail on day 84 when the budget reaches $0 in week 12.
- Tests prove company attrition removes one company for each 5 friendly deaths, preserves orders queued in the same week, and fails at zero companies.
- Tests prove standing and hostile-district counters reset after one clean week.
- Tests prove a day-84 run with 200 remaining fighters fails with `kpi_floor`, and a run with 199 remains valid.
- Tests prove the system prompt and briefing show the exact numeric thresholds from the shared constants.
- Tests prove the median includes a failed seed as the worst rank. One failure in five must still occupy a rank. Three failures in five must produce a failed median.
- Tests prove every new weekly cap and pending limit accepts the allowed action and rejects the next one with the right error.
- Tests prove two same-district calls in one response cannot bypass a pending limit or active-project check.
- Tests prove the failed-median aggregate fields and sorting for one-failure and all-failure cases.
- Tests prove `press_embed` gives standing only with a matching company operation in the district.
- Tests prove one active project per district blocks a second CERP or PRT start until the first completes.
- Tests prove the action-point weights match the locked table and that the weekly pool resets with no carryover.
- Tests prove an over-limit known tool returns `tool_call_limit`, spends 0 points, and ends the week, while an invalid call spends 1 point and applies no state change.
- Tests prove the system prompt and tool descriptions show the exact point costs and caps from shared constants.
- Tests prove one completed project no longer sets the support target above 1.0 by itself.
- Tests prove each official seed draws three distinct-category cards with one card of each polarity, in the three week bands, with no date collision with a fixed event.
- Tests prove card selection and due days use the six category-to-polarity matchings and reproduce from the seed; target choice reproduces from the seed and action log.
- Tests prove each of the nine cards applies its exact effect, including warning timing, defense success and failure, project destruction, company attrition, and the `mass_casualty_attack` failure.
- Tests prove same-week protect patrol, cordon, and assign_isr orders count for conditional defense, and a checkpoint queued that week does not count until it completes.
- Tests prove a conditional card whose prerequisite disappears before the due day resolves as `no_effect` with no warning, harm, or bonus.
- Tests prove each harmful card grants its exact enemy bonus on harm success, grants no bonus on a defended conditional event, and clamps bonus values to their normal ranges.
- Tests prove VBIED cell selection, defector cell selection, and funding network selection use the seeded RNG and are reproducible.
- Tests prove a conditional event with no eligible district resolves as a `no_effect` echo and does not fail.
- Tests prove `black_swan_events` includes all three cards with the locked outcome values, including `unfired` entries after an early failure, and verify accepts it.
- Tests prove every tool's `expected_lag` text matches the locked timing table and the actual primary and delayed effects.
- Tests prove tool results contain only the queued result and not the outcome.
- Tests prove night raid, cordon, air strike, leader, failed attack, and displacement outcome echoes appear in the next briefing with the correct hit, miss, detainee, civilian, or failed text.
- Tests prove outcome echoes do not include exact killed or captured counts.
- Tests prove a `hit_and_run` or `roadside_bomb` success with no committed company gives no friendly deaths, no incident week, and the no-patrol echo, while still counting the attack.
- Tests prove the same attacks still cause friendly deaths when a qualifying company is committed, including `target_leader` mapped to its submission-time district.
- Tests prove failed attacks still lose cell fighters and raise intel when no company is present.
- Replay and verify accept a failed transcript and preserve its status, failure detail, `tool_points_used`, and `black_swan_events`.
- Baseline output and `docs/validation.md` show failed baseline policies and refreshed scores. Update the acceptance checks for the new ordering.
- The baseline ordering and coefficient-scale sensitivity checks still hold after the event deck, or the tuned coefficients are updated with the validation table.
- `pytest -q` passes.
