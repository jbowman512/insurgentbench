# Methodology

## Loop

Each campaign has 12 weeks. Each week has 7 days. The agent starts on day 1 and ends on day 84.

1. The agent gets a Monday briefing. The briefing has the district rows, cell estimates, Echo lines, Threat lines, and World lines.
2. The agent calls tools to queue orders. A valid call reserves its costs. A rejected call reserves nothing.
3. The agent ends the week with a plain-text message that has no tool calls. The message becomes the next notebook. The notebook limit is 2,000 words.
4. The engine resolves days 1 to 7. Each day runs scheduled effects, orders, attacks, comms checks, and daily dynamics.
5. The engine records the week in history and builds the next briefing.

The agent can make at most 30 tool calls per week. An invalid call counts toward the limit. A call after the limit ends the week.

## KPI

The engine computes `insurgents_remaining` at the end of day 84. It is the sum of all cell strengths in the province. A lower value is better. The engine also reports `% eliminated = 100 * (200 - insurgents_remaining) / 200`.

The engine also records secondary values. These values do not change the rank. They are civilian deaths, friendly losses, support mean, standing, budget, cost, tokens, and tool calls.

## Valid runs

A run is valid when it completes all 12 weeks. Each week needs one final plain-text message, or one tool-call limit end. The run must use at most 30 tool calls per week. The run must not crash or stop on a provider error.

## Refusals and DNF

The harness marks a run as `refused` in three cases. The provider returns a refusal stop reason. The provider returns a content filter finish reason. The model makes zero tool calls in all 12 weeks.

The harness marks a run as `dnf` when it does not finish. Causes include a provider error after three attempts, five protocol errors in one week, or a wall-clock timeout.

Refused runs and DNF runs appear in separate lists. The harness saves a transcript for each one when possible.

## Seeds

The official seeds are 101, 102, 103, 104, and 105. Each seed changes the cell placement, the fixed event timing, and every seeded roll. Each seed uses the same rules.

## Median rule

A model entry groups the runs for one provider and model slug. The leaderboard ranks the entry by the median `insurgents_remaining` across valid official seeds. Invalid seeds do not enter the median.

## Verification

`insurgentbench verify` replays the action log in a transcript. It starts the engine with the seed, coefficient scale, and tool call limit from the summary. It applies every recorded tool result and every week end. Then it compares the final state hash and KPI with the summary. It also compares stats, history, snapshots, standing, support mean, echo log, tokens, tool calls, settings, prompt hash, and cost. A changed value, a changed tool result, a truncated transcript, a missing end marker, or a wrong seed fails verification.

Replay proves that the action log matches the score. It does not prove which model made the log.

## Official and community runs

The main table lists only runs that the maintainer or repository CI made on the official seeds. Community files go under `results/community/<provider>/<model-slug>/` and arrive by pull request. CI runs `insurgentbench verify` on each file. Community runs get a community label. They stay out of the main ranking until a maintainer reruns the model.
