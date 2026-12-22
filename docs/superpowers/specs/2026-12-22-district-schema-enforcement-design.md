# District schema enforcement design

## Intent

Stop model tool calls with invalid district values from consuming the weekly tool-call limit. Model runs waste calls on inputs that the tool schema can reject before the call reaches the engine. Error results must also tell the model how to correct the call.

## Goals

- Add the valid district IDs to every district tool argument schema as an `enum`.
- List valid values in enum validation errors and district errors.
- Write a `tool_call_limit` result for every tool call in a response when the call limit ends the week.
- Keep the existing tools protocol system prompt text and its prompt hash unchanged.

## Non-goals

- No one-shot example in the system prompt.
- No rule change for the call limit or for its score effect.
- No change to briefing content, notebook rules, or cell ID validation.
- No state-dependent cell ID enum.

## Approaches

1. Add a static district enum from `scenarios.DISTRICTS` and make validation errors list allowed values.
2. Add a prompt example and stronger wording. This relies on model behavior and changes the system prompt hash.
3. Stop counting invalid calls toward the limit. This changes benchmark rules and comparability with published runs.

Use approach 1. Do not use approach 2. Approach 3 is out of scope.

## Constraints

- Keep the engine deterministic and pure.
- Keep runtime dependencies to `httpx` and `jinja2`.
- Use Simplified Technical English in docs and commit messages.
- Keep all 20 tools and their costs in sync.
- Existing tools-protocol transcripts must still verify.
- The JSON protocol dumps schemas into the system prompt, so its prompt hash changes.

## Design

`engine/tools.py` derives the district enum from `scenarios.DISTRICTS` so the scenario file is the only list of district IDs. Every tool schema with a district field gets the same enum list: `D1` through `D9`. The district property description says to use a district ID from the briefing.

`_validate_value` includes allowed values for any enum failure in this form:

`Invalid argument: district. Use one of: D1, D2, D3, D4, D5, D6, D7, D8, D9.`

`_require_district` includes the valid IDs from the current state in this form:

`Unknown district 'D1'. Use one of: D2, D3, D4, D5, D6, D7, D8, D9.`

`agents/loop.py` writes a `tool_call_limit` result for the call that reaches the limit and for each remaining call in the same provider response. It counts every result in `tool_calls` and writes one `end_week` entry with reason `tool_call_limit`. Transcript replay accepts each limit result and still matches the summary tool-call count.

## Problem context

A model can emit a batch of calls with invalid district values in one response. Each rejected call uses the weekly call limit. A response that crosses the call limit can also leave its later calls without results. Pending-state visibility and notebook loss are follow-on concerns and are not part of this change.

## Verification

- Unit tests prove every district tool schema has the district enum and that enum and district errors list valid values.
- A loop test proves a response that crosses the call limit writes one result per emitted call. The test also proves that the transcript stays valid.
- Existing tools-protocol transcripts still verify because the system prompt text does not change.
- `pytest -q` passes.
