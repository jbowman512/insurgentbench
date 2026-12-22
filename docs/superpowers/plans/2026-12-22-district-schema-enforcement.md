# District Schema Enforcement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add district IDs to tool schemas, make schema errors list valid values, and write a tool result for every call in a response that crosses the call limit.

**Architecture:** `engine/tools.py` derives a static district enum from `scenarios.DISTRICTS` and puts it on all district tool schemas. Enum and district errors list allowed values. `agents/loop.py` writes a `tool_call_limit` result for every remaining call in the provider response.

**Tech Stack:** Python 3.12, `pytest`.

**Spec:** `docs/superpowers/specs/2026-12-22-district-schema-enforcement-design.md`

## Global Constraints

- Keep the engine deterministic and pure.
- Keep runtime dependencies to `httpx` and `jinja2`.
- Use Simplified Technical English in docs and commit messages.
- Do not change the tools-protocol system prompt text or its prompt hash.
- Keep all 20 tools and their costs in sync.
- Do not change call-limit rules, briefing content, notebook rules, or cell ID validation.

## Review Focus

1. A response crosses the call limit with more than one remaining call: each remaining call has one limit result and the week ends once.
2. A district value uses a name plus ID, a lowercase ID, or a non-string type: the call is rejected and state does not change.
3. An integer enum gets an invalid value (`request_surge` with `companies: 1`): the error lists `2, 3`.
4. A valid district ID is absent from the current state: the district error lists the remaining state IDs.
5. Transcript verification accepts a week with several limit results, and the summary tool-call count matches the tool-result count.

---

### Task 1: District enum and actionable validation errors

**Files:**
- Modify: `src/insurgentbench/engine/tools.py`
- Test: `tests/engine/test_tools.py`

**Interfaces:**
- Consumes: `scenarios.DISTRICTS`, `tool_schemas()`, `submit_order()`, `OrderError`.
- Produces: every tool schema with a `district` property has `properties.district.enum` equal to `["D1", ..., "D9"]` and a description that mentions the briefing. Enum errors have the text `Invalid argument: <key>. Use one of: <values>.`. District errors have the text `Unknown district '<id>'. Use one of: <state ids>.`.

- [ ] **Step 1: Write the failing tests**

Change the existing `make_initial_state` import in `tests/engine/test_tools.py` to `from insurgentbench.engine.scenarios import DISTRICTS, make_initial_state`, then add these tests:

```python
def test_district_schema_has_valid_ids():
    ids = [district["id"] for district in DISTRICTS]
    district_schemas = [
        schema
        for schema in tool_schemas()
        if "district" in schema["parameters"]["properties"]
    ]
    assert district_schemas
    for schema in district_schemas:
        prop = schema["parameters"]["properties"]["district"]
        assert prop["enum"] == ids
        assert "briefing" in prop["description"]


def test_invalid_enum_error_lists_allowed_values():
    s = make_initial_state(101)
    with pytest.raises(
        OrderError,
        match=r"Invalid argument: district\. Use one of: D1, D2, D3, D4, D5, D6, D7, D8, D9\.",
    ):
        submit_order(
            s,
            "deploy_patrol",
            {"district": "D5 Aldermere", "companies": 1, "posture": "presence"},
        )
    with pytest.raises(OrderError, match=r"Use one of: 2, 3\."):
        submit_order(s, "request_surge", {"companies": 1})
    with pytest.raises(OrderError, match=r"Invalid argument: district\. Use one of:"):
        submit_order(s, "assign_isr", {"district": "d5"})
    with pytest.raises(OrderError, match=r"Invalid argument: district\."):
        submit_order(s, "assign_isr", {"district": 5})


def test_unknown_district_error_lists_state_ids():
    s = make_initial_state(101)
    del s.districts["D1"]
    with pytest.raises(
        OrderError,
        match=r"Unknown district 'D1'\. Use one of: D2, D3, D4, D5, D6, D7, D8, D9\.",
    ):
        submit_order(s, "assign_isr", {"district": "D1"})
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/engine/test_tools.py -v`
Expected: the three new tests fail because the schema has no enum and the errors do not list values.

- [ ] **Step 3: Implement the schema enum and error messages in `src/insurgentbench/engine/tools.py`**

Import `DISTRICTS` from `.scenarios`. Replace `_DISTRICT` so it is a new dict with:

```python
_DISTRICT = {
    "type": "string",
    "enum": [district["id"] for district in DISTRICTS],
    "description": "District ID from the briefing.",
}
```

In `_validate_value`, change the enum rejection to include the allowed values:

```python
if "enum" in spec and value not in spec["enum"]:
    allowed = ", ".join(str(item) for item in spec["enum"])
    raise OrderError(f"Invalid argument: {key}. Use one of: {allowed}.")
```

In `_require_district`, change the rejection to include the IDs in `state.districts` in sorted order:

```python
if district_id not in state.districts:
    allowed = ", ".join(sorted(state.districts))
    raise OrderError(f"Unknown district '{district_id}'. Use one of: {allowed}.")
```

- [ ] **Step 4: Run the tool tests and check the prompt hash is unchanged**

Run: `pytest tests/engine/test_tools.py -v`
Expected: PASS.

Run: `python3 -c "from insurgentbench.agents.prompts import prompt_hash; print(prompt_hash())"`
Expected: the value is `fb8543d02f3ea710d760261d48afe11279008a49d17a8288dfa6db8812b792c3`.

- [ ] **Step 5: Commit**

```bash
git add tests/engine/test_tools.py src/insurgentbench/engine/tools.py
git commit -m "Add district enum to tool schemas and errors"
```

### Task 2: Complete tool results at call limit

**Files:**
- Modify: `src/insurgentbench/agents/loop.py`
- Test: `tests/agents/test_loop.py`

**Interfaces:**
- Consumes: `ToolCallLimitError`, `ProviderResponse.tool_calls`.
- Produces: for each provider response that crosses the call limit, one `tool_result` transcript entry and one tool-result message per emitted call. The first call after the available limit and all later calls in that response get `{"ok": False, "error": "tool_call_limit"}`. One `end_week` entry has reason `tool_call_limit`, and the summary `tool_calls` count equals the number of `tool_result` entries.

- [ ] **Step 1: Write the failing test**

Add the `verify_run` import and this provider and test to `tests/agents/test_loop.py`:

```python
from insurgentbench.agents.verify import verify_run


class BatchLimitProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return ProviderResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id=f"c{index}",
                        name="brief_legislature",
                        arguments={"focus": "progress"},
                    )
                    for index in range(1, 5)
                ],
                usage=USAGE,
                stop_reason="tool_calls",
            )
        return ProviderResponse(
            text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop"
        )


def test_limit_hit_batch_writes_result_for_each_call(tmp_path):
    summary = run_episode(
        101,
        BatchLimitProvider(),
        RunSettings(provider="fake", model="m", max_tool_calls_per_week=2),
        tmp_path,
    )
    assert summary["status"] == "valid"
    assert summary["tool_calls"] == 4
    lines = [
        json.loads(line)
        for line in (tmp_path / "seed-101.jsonl").read_text().splitlines()
        if line.strip()
    ]
    results = [entry for entry in lines if entry["type"] == "tool_result"]
    assert [entry["tool_call_id"] for entry in results] == ["c1", "c2", "c3", "c4"]
    assert [entry["result"].get("error") for entry in results] == [
        None,
        None,
        "tool_call_limit",
        "tool_call_limit",
    ]
    week_one_ends = [
        entry
        for entry in lines
        if entry["type"] == "end_week" and entry["week"] == 1
    ]
    assert len(week_one_ends) == 1
    assert week_one_ends[0]["week_end_reason"] == "tool_call_limit"
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/agents/test_loop.py::test_limit_hit_batch_writes_result_for_each_call -v`
Expected: FAIL because only `c1`, `c2`, and `c3` have results.

- [ ] **Step 3: Implement complete batch results in `src/insurgentbench/agents/loop.py`**

Inside the weekly loop, define a local helper that writes one `tool_result` transcript entry and appends one tool-result message for a call and result. Use the helper for normal results, rejected results, and limit results so the JSON and tools protocols keep their current message shapes.

Change the tool-call loop to `for call_index, call in enumerate(response.tool_calls):`. In the `ToolCallLimitError` branch, write a limit result for the triggering call, then for each call in `response.tool_calls[call_index + 1:]`, increment `tool_calls_count` and write the same limit result with that call's ID and arguments. Append each result message. Then call `engine.end_week(notebook=None)`, write one `end_week` entry, and break out of the loop as today.

- [ ] **Step 4: Run the loop tests and full verification**

Run: `pytest tests/agents/test_loop.py -v`
Expected: PASS.

Run: `pytest -q`
Expected: PASS.

Run: `insurgentbench verify results/openai/deepseek-deepseek-v4-1-flash-1214/seed-101.json`
Expected: valid.

- [ ] **Step 5: Commit**

```bash
git add tests/agents/test_loop.py src/insurgentbench/agents/loop.py
git commit -m "Write tool results for calls after limit"
```
