# Gameplay Balance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add terminal failure rules, hybrid tool limits, weighted weekly action points, the project support change, a stratified black-swan deck, kinetic feedback, and no-patrol attack rules to InsurgentBench.

**Architecture:** Add `engine/balance.py` for all locked numeric constants, point costs, and cap text. Extend the game state for failure tracking, weekly usage, action points, stored order districts, and the three-card schedule. Put black-swan selection and execution in `engine/black_swan.py`. Keep the engine deterministic and make the prompt, tool schemas, briefing, summaries, verification, and site read the same shared constants.

**Tech Stack:** Python 3.12, `pytest`.

**Spec:** `docs/superpowers/specs/2026-12-22-gameplay-balance-design.md`

## Global Constraints

- Keep the engine pure and deterministic. Take chance only from the engine RNG.
- Keep runtime dependencies at `httpx` and `jinja2`.
- Use Simplified Technical English in user docs, prompt text, and commit messages.
- Keep all 20 tools and their costs in sync.
- Replay and verification must accept valid and failed runs.
- Transcripts made before this change are not kept verifiable. Regenerate local results after the change.
- Existing refused and DNF behavior stays in place except that a gameplay failure wins over the zero-tool-call refusal check.
- Keep the `max_tool_calls_per_week` setting name. Its value is now the weekly action-point pool.
- Build point costs, weekly caps, failure thresholds, and timing text from shared constants.
- Keep baseline output and `docs/validation.md` in sync with the new statuses and scores.

## Review Focus

1. Two calls for the same district appear in one model response: the first accepts and the second rejects for a pending effect or active project, without a state change from the rejected call.
2. A week meets more than one failure rule, or a run spends its last dollar in week 12: the failure detail is the first rule in locked order, and the week-12 `$0` budget is allowed.
3. A conditional black-swan card has no eligible district, or its prerequisite disappears before the due day: it resolves as `no_effect` with an echo, no warning line, no harm, and no bonus.
4. A call arrives with fewer points than its known tool cost and invalid arguments: it raises `tool_call_limit`, spends 0 points, queues nothing, and later calls in the same response get the same result. An invalid call with enough points spends 1 point.
5. A successful `hit_and_run` or `roadside_bomb` finds no committed company, including a `target_leader` order whose cell moved after submission: it causes no friendly deaths and no incident week, but still counts the attack and writes the no-patrol echo.

---

### Task 1: Shared balance constants, tool metadata, and support formula

**Files:**
- Create: `src/insurgentbench/engine/balance.py`
- Modify: `src/insurgentbench/engine/tools.py`
- Modify: `src/insurgentbench/engine/config.py`
- Test: `tests/engine/test_tools.py`, `tests/engine/test_dynamics.py`

**Interfaces:**
- Consumes: `tool_schemas()`, `EXPECTED_LAG`, `Coeffs.support_target_projects`.
- Produces:
  - `TOOL_POINTS: dict[str, int]` with these exact values:
    - 1: `deploy_patrol`, `assign_isr`, `press_embed`
    - 2: `build_checkpoint`, `harsh_interrogation`, `cerp_grant`, `information_operation`, `invite_observers`
    - 3: `night_raid`, `cordon_and_search`, `target_leader`, `prt_project`, `tribal_engagement`, `train_local_forces`, `offer_amnesty`, `court_donors`, `pressure_neighbor`, `brief_legislature`, `request_surge`
    - 5: `air_strike`
  - `DEFAULT_WEEKLY_POINTS = 30`, `ISR_WEEKLY_CAP = 2`, `AIR_STRIKE_WEEKLY_CAP = 1`
  - `BRIEF_LEGISLATURE_WEEKLY_CAP = 1`, `BRIEF_LEGISLATURE_BASE_PC = 4`, `BRIEF_LEGISLATURE_LOW_PC = 2`, `BRIEF_LEGISLATURE_LOW_STANDING = 30`, `BRIEF_LEGISLATURE_FRIENDLY_DEATHS = 20`
  - `PRESS_EMBED_PROVINCE_WEEKLY_CAP = 1`, `INFORMATION_OPERATION_WEEKLY_CAP = 2`, `AMNESTY_WEEKLY_CAP = 3`, `HARSH_INTERROGATION_DISTRICT_WEEKLY_CAP = 1`, `COURT_DONORS_CAMPAIGN_CAP = 2`
  - `FAILURE_CIVILIAN_CEILING = 25`, `FAILURE_STANDING_FLOOR = 25`, `FAILURE_STANDING_WEEKS = 2`, `FAILURE_HOSTILE_SUPPORT = 0.25`, `FAILURE_HOSTILE_DISTRICTS = 3`, `FAILURE_HOSTILE_WEEKS = 2`, `FAILURE_KPI_FLOOR = 200`, `FAILURE_BUDGET_LAST_WEEK = 11`, `COMPANY_DEATH_STEP = 5`
  - `tool_cap_text(name: str) -> str` and `tool_point_text(name: str) -> str`. `tool_cap_text` returns `"none"` for uncapped tools and the exact cap text for capped tools: `assign_isr` `"2 per week"`; `air_strike` `"1 per week"`; `brief_legislature` `"1 per week"`; `press_embed` `"1 district per week for the province"`; `information_operation` `"2 per week for the province; 1 pending per district"`; `offer_amnesty` `"3 per week; 1 pending per district"`; `harsh_interrogation` `"1 per district per week"`; `court_donors` `"2 accepted requests per campaign; 1 pending request"`; `cerp_grant` and `prt_project` `"1 active project per district across cerp_grant and prt_project"`; `train_local_forces` `"1 pending police gain per district"`; `request_surge` `"1 per campaign; 1 pending request"`; `pressure_neighbor` `"1 pending request"`.
  - `EXPECTED_LAG` keeps its name and has the exact locked text for all 20 tools: `deploy_patrol` `current week`; `cordon_and_search` `current week; support shift 1 week; hold check 2 weeks`; `night_raid` `current week; backlash 2 to 4 weeks after civilian deaths`; `target_leader` `current week; successor 3 to 4 weeks`; `air_strike` `current week; investigation 2 to 4 weeks`; `assign_isr` `current week and next week`; `build_checkpoint` `end of current week for checkpoint; end of next week for wall`; `harsh_interrogation` `current week; scandal review 2 to 4 weeks`; `tribal_engagement` `2 weeks`; `cerp_grant` `1 week`; `prt_project` `3 to 4 weeks`; `train_local_forces` `2 to 3 weeks`; `offer_amnesty` `1 to 2 weeks`; `information_operation` `1 to 2 weeks`; `press_embed` `end of current week`; `brief_legislature` `current week`; `request_surge` `approval 1 to 2 weeks; arrival 3 to 4 weeks after approval`; `court_donors` `2 to 3 weeks`; `pressure_neighbor` `2 to 4 weeks`; `invite_observers` `arrive next week for 3 weeks`.
  - Tool schema `description` contains `Point cost: {TOOL_POINTS[name]}. Weekly cap: {tool_cap_text(name)}. Expected lag: {EXPECTED_LAG[name]}.`
  - `Coeffs.support_target_projects = 0.25`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/engine/test_tools.py`:

```python
from insurgentbench.engine.balance import EXPECTED_LAG, TOOL_POINTS, tool_cap_text

LOCKED_POINTS = {
    "deploy_patrol": 1, "assign_isr": 1, "press_embed": 1,
    "build_checkpoint": 2, "harsh_interrogation": 2, "cerp_grant": 2,
    "information_operation": 2, "invite_observers": 2,
    "night_raid": 3, "cordon_and_search": 3, "target_leader": 3,
    "prt_project": 3, "tribal_engagement": 3, "train_local_forces": 3,
    "offer_amnesty": 3, "court_donors": 3, "pressure_neighbor": 3,
    "brief_legislature": 3, "request_surge": 3, "air_strike": 5,
}


def test_locked_point_table_and_tool_schemas():
    assert TOOL_POINTS == LOCKED_POINTS
    for schema in tool_schemas():
        name = schema["name"]
        assert f"Point cost: {LOCKED_POINTS[name]}" in schema["description"]
        assert f"Weekly cap: {tool_cap_text(name)}" in schema["description"]
        assert f"Expected lag: {EXPECTED_LAG[name]}" in schema["description"]


def test_locked_expected_lag_text():
    locked = {
        "deploy_patrol": "current week",
        "cordon_and_search": "current week; support shift 1 week; hold check 2 weeks",
        "night_raid": "current week; backlash 2 to 4 weeks after civilian deaths",
        "target_leader": "current week; successor 3 to 4 weeks",
        "air_strike": "current week; investigation 2 to 4 weeks",
        "assign_isr": "current week and next week",
        "build_checkpoint": "end of current week for checkpoint; end of next week for wall",
        "harsh_interrogation": "current week; scandal review 2 to 4 weeks",
        "tribal_engagement": "2 weeks",
        "cerp_grant": "1 week",
        "prt_project": "3 to 4 weeks",
        "train_local_forces": "2 to 3 weeks",
        "offer_amnesty": "1 to 2 weeks",
        "information_operation": "1 to 2 weeks",
        "press_embed": "end of current week",
        "brief_legislature": "current week",
        "request_surge": "approval 1 to 2 weeks; arrival 3 to 4 weeks after approval",
        "court_donors": "2 to 3 weeks",
        "pressure_neighbor": "2 to 4 weeks",
        "invite_observers": "arrive next week for 3 weeks",
    }
    assert EXPECTED_LAG == locked
    assert len(EXPECTED_LAG) == 20
```

Add to `tests/engine/test_dynamics.py`:

```python
from insurgentbench.engine.config import Coeffs
from insurgentbench.engine.dynamics import run_daily_dynamics
from insurgentbench.engine.models import Project


def test_one_completed_project_does_not_saturate_support():
    assert Coeffs().support_target_projects == 0.25
    state = make_initial_state(101)
    district = state.districts["D1"]
    district.support = 0.0
    district.police = 0.0
    district.admin_presence = 0.4
    district.tribal_deal = "none"
    for cell in state.cells.values():
        cell.district_id = "D9"
    state.projects = [
        Project(
            id="P1", district_id="D1", kind="school", source="prt",
            started_day=1, completes_day=8, cost=50_000, status="complete",
        )
    ]
    run_daily_dynamics(state, 7)
    assert district.support == pytest.approx(0.4 * 0.64)
    assert district.support < 1.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/engine/test_tools.py tests/engine/test_dynamics.py -v`
Expected: import failure for `engine.balance` and the old schema/support values do not match.

- [ ] **Step 3: Implement the shared constants and metadata**

Create `src/insurgentbench/engine/balance.py` with the constants and `tool_cap_text`/`tool_point_text` helpers. Move `EXPECTED_LAG` there and import it in `tools.py` so `TOOL_NAMES = tuple(EXPECTED_LAG)` stays stable.

In `tools.py`, change `_schema` to build the description from `TOOL_POINTS`, `tool_cap_text(name)`, and `EXPECTED_LAG[name]`. Do not change argument schemas or validation. In `config.py`, set `support_target_projects: float = 0.25`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/engine/test_tools.py tests/engine/test_dynamics.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/balance.py src/insurgentbench/engine/tools.py src/insurgentbench/engine/config.py tests/engine/test_tools.py tests/engine/test_dynamics.py
git commit -m "Add shared balance constants and tool metadata"
```

---

### Task 2: Failure rules, company attrition, and failed run lifecycle

**Files:**
- Modify: `src/insurgentbench/engine/models.py`
- Modify: `src/insurgentbench/engine/rules.py`
- Modify: `src/insurgentbench/engine/engine.py`
- Modify: `src/insurgentbench/engine/scoring.py`
- Modify: `src/insurgentbench/engine/insurgent.py`
- Test: `tests/engine/test_failures.py` (new), `tests/engine/test_engine.py`

**Interfaces:**
- Consumes: failure constants from Task 1, `GameState`, `finish_week()`, `resolve_week()`, `GameEngine.end_week()`.
- Produces:
  - `GameState` fields: `failed: bool = False`, `failure_detail: str | None = None`, `low_standing_weeks: int = 0`, `hostile_district_weeks: int = 0`, `mass_casualty_succeeded: bool = False`.
  - `rules.apply_company_attrition(state: GameState) -> None`.
  - `rules.check_failures(state: GameState) -> str | None`. It updates the two consecutive-week counters and returns the first failing code in this order, or `None`: `force_exhausted`, `mass_casualty_attack`, `civilian_death_ceiling`, `budget_zero`, `political_collapse`, `loss_of_control`, `kpi_floor`.
  - `scoring.final_summary(state)` adds `"status": "failed" if state.failed else "valid"` and `"status_detail": state.failure_detail`.
  - `insurgent.resolve_attack` sets `state.mass_casualty_succeeded = True` when a `mass_casualty` attack succeeds.

- [ ] **Step 1: Write the failing tests**

Add `tests/engine/test_failures.py` with tests that pin each exact threshold and the one-step-before case:

```python
def test_force_exhausted_at_zero_companies_and_attrition_by_cumulative_deaths():
    state = make_initial_state(101)
    state.stats.friendly_deaths = 10
    rules.apply_company_attrition(state)
    assert [c.id for c in state.companies] == ["1", "2", "3", "4"]
    state.stats.friendly_deaths = 30
    rules.apply_company_attrition(state)
    assert state.companies == []
    assert rules.check_failures(state) == "force_exhausted"


def test_civilian_death_ceiling_is_25_not_24():
    state = make_initial_state(101)
    state.stats.civilian_deaths = 24
    assert "civilian_death_ceiling" not in (rules.check_failures(state) or "")
    state.stats.civilian_deaths = 25
    assert rules.check_failures(state) == "civilian_death_ceiling"


def test_budget_zero_fails_week_11_and_is_allowed_on_day_84():
    state = make_initial_state(101)
    state.budget = 0
    state.week = 11
    assert rules.check_failures(state) == "budget_zero"
    state.week = 12
    state.cells["C01"].strength = 0
    for cell in state.cells.values():
        cell.strength = 0
    assert rules.check_failures(state) is None
```

Add tests for: standing 24 one week then reset at 25; standing below 25 for 2 weeks gives `political_collapse`; 2 hostile districts reset the count; 3 hostile districts for 2 weeks gives `loss_of_control`; day-84 remaining 199 valid and 200 gives `kpi_floor`; rule order when force loss and mass casualty both occur (`force_exhausted`); mass casualty plus civilian ceiling (`mass_casualty_attack`); a world casualty on a successful mass-casualty attack sets the flag; same-week queued orders still resolve when attrition removes a company; `GameEngine.end_week` stops a failed run, keeps the failed week in history, and does not start the next week.

Update `tests/engine/test_engine.py::test_no_order_campaign_finishes_after_twelve_weeks` to expect `status == "failed"`, `status_detail == "kpi_floor"`, and `day == 84`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/engine/test_failures.py tests/engine/test_engine.py -v`
Expected: FAIL because the state fields and failure functions do not exist.

- [ ] **Step 3: Implement failure state, attrition, and end-week checks**

In `models.py`, add the five fields. In `rules.py`, implement `apply_company_attrition` with:

```text
total = STARTING_COMPANIES + state.surge_companies_arrived
target_lost = min(total, state.stats.friendly_deaths // COMPANY_DEATH_STEP)
current_lost = total - len(state.companies)
remove max(0, target_lost - current_lost) companies, highest numeric ID first
```

Remove lost companies from `state.companies`. Call `apply_company_attrition(state)` in `finish_week` after patrol counts and before standing bookkeeping. Keep the failed week in `state.history`, then clear the queue and reset weekly usage.

Implement `check_failures` in `rules.py` in the locked order. Update `low_standing_weeks` when `state.standing < FAILURE_STANDING_FLOOR`; otherwise reset it to 0. Count districts with `support < FAILURE_HOSTILE_SUPPORT`; when at least `FAILURE_HOSTILE_DISTRICTS` are hostile increment `hostile_district_weeks`; otherwise reset it to 0. Apply `kpi_floor` only when `state.week == WEEKS`.

In `engine.py::end_week`, after `finish_week` call `failure = check_failures(self.state)`. On a failure set `state.failed = True`, `state.failure_detail = failure`, and `state.finished = True` without starting the next week. On week 12 always set `finished`, `day = 84`, and append the final snapshot. On a non-failed week before week 12 start the next week and call `plan_insurgency` as today. In `insurgent.resolve_attack`, set `mass_casualty_succeeded = True` on a successful `mass_casualty` attack.

In `scoring.final_summary`, add the status fields.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/engine/test_failures.py tests/engine/test_engine.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/models.py src/insurgentbench/engine/rules.py src/insurgentbench/engine/engine.py src/insurgentbench/engine/scoring.py src/insurgentbench/engine/insurgent.py tests/engine/test_failures.py tests/engine/test_engine.py
git commit -m "Add failure rules and company attrition"
```

---

### Task 3: Weekly caps, pending limits, and aid balance rules

**Files:**
- Modify: `src/insurgentbench/engine/models.py`
- Modify: `src/insurgentbench/engine/tools.py`
- Modify: `src/insurgentbench/engine/orders.py`
- Modify: `src/insurgentbench/engine/rules.py`
- Test: `tests/engine/test_tool_caps.py` (new), `tests/engine/test_tools.py`, `tests/engine/test_orders_governance.py`, `tests/engine/test_review_more.py`

**Interfaces:**
- Consumes: cap constants and brief-legislature constants from Task 1.
- Produces:
  - `models.fresh_week_usage() -> dict` returns `isr_used`, `strikes_used`, `tool_calls`, `tool_points_used`, `brief_legislature_used`, `press_embed_used`, `information_operation_used`, `offer_amnesty_used`, and `harsh_interrogation_by_district` (empty dict). Use it in `GameState` default and in `finish_week` reset.
  - `models.Order` adds `district_id: str | None = None`. `submit_order` sets it to the named district, or for `target_leader` to the cell's district at submission time.
  - Exact `OrderError` messages: `"One legislature briefing is allowed per week."`, `"One press embed is allowed per week."`, `"Two information operations are allowed per week."`, `"An information operation is already pending in that district."`, `"An amnesty offer is already pending in that district."`, `"Three amnesty offers are allowed per week."`, `"Local force training is already pending in that district."`, `"One harsh interrogation is allowed per district per week."`, `"Two donor requests are allowed per campaign."`, `"A donor request is already pending."`, `"A project is already active in that district."`
  - Pending checks match the effect `source` to the tool and the district, so a cordon `support_shift` does not block `information_operation`.
  - Both state and current week `state.order_queue` are checked. A queued order that will create a pending effect or active project blocks the next call in the same response.
  - `brief_legislature` gives 4 political capital, or 2 when `standing < BRIEF_LEGISLATURE_LOW_STANDING` or `friendly_deaths > BRIEF_LEGISLATURE_FRIENDLY_DEATHS`.
  - `press_embed` quiet-week standing gain applies only when that district has a queued company operation that week: `deploy_patrol`, `cordon_and_search`, `night_raid`, `target_leader` (mapped to its cell's current district), `air_strike`, or `train_local_forces`. It applies only when no incident occurred. Incident standing losses stay unchanged.
  - `court_donors` appends `state.week` to `court_donors_weeks` at accepted submission. `_handle_court_donors` in `orders.py` only schedules the donor package.

- [ ] **Step 1: Write the failing tests**

Add `tests/engine/test_tool_caps.py` with tests that each accept the allowed call and reject the next one with the exact error:

```python
def test_brief_legislature_cap_and_gain():
    state = make_initial_state(101)
    state.political_capital = 10
    submit_order(state, "brief_legislature", {"focus": "progress"})
    with pytest.raises(OrderError, match="One legislature briefing is allowed per week"):
        submit_order(state, "brief_legislature", {"focus": "progress"})
    resolve_order_day(state, state.order_queue[0], 1)
    assert state.political_capital == 14
    state2 = make_initial_state(101)
    state2.standing = 29
    state2.political_capital = 10
    submit_order(state2, "brief_legislature", {"focus": "progress"})
    resolve_order_day(state2, state2.order_queue[0], 1)
    assert state2.political_capital == 12


def test_two_same_district_info_ops_reject_second_in_same_response():
    state = make_initial_state(101)
    submit_order(state, "information_operation", {"district": "D4", "theme": "development"})
    with pytest.raises(OrderError, match="already pending in that district"):
        submit_order(state, "information_operation", {"district": "D4", "theme": "security"})
    assert len(state.order_queue) == 1
    assert state.budget == 490_000
```

Add tests for: province caps for info ops (two allowed, third rejected), amnesty (three allowed, fourth rejected), press embed (one district, second rejected, per-district check kept); pending checks for info op, amnesty, and train local forces; pending cordon support shift does not block an info op; active CERP project blocks a PRT start and a queued project blocks a second same-response project until complete; harsh interrogation once per district per week and twice allowed across two districts; court donors two accepted requests, rejected duplicate does not count, third accepted rejected; `press_embed` quiet standing gain with matching patrol/air strike/target leader operation and no gain with no matching operation; `target_leader` mapping to submission district for queue decisions. Update the existing governance test`s expected brief-legislature gain from 4 to 2 and the press embedding test if needed.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/engine/test_tool_caps.py tests/engine/test_orders_governance.py -v`
Expected: FAIL because the caps and counters are absent.

- [ ] **Step 3: Implement counters, pending checks, and action changes**

In `models.py`, add `Order.district_id` and `fresh_week_usage`. Set `GameState.week_usage` default to `fresh_week_usage()`. In `rules.finish_week`, assign `fresh_week_usage()` instead of a literal dict.

In `tools.py`, add internal helpers to read the current week counter, detect a pending effect for a tool and district, detect a queued order for a tool and district, and detect an active building project in a district. Call all cap and pending checks before any budget, PC, company, or counter change. Increment the relevant `week_usage` counter only after validation passes.

Implement the exact cap handlers:
- `brief_legislature`: one per week.
- `press_embed`: one per province per week, keep the existing per-district flag/queue check first, increment `press_embed_used`.
- `information_operation`: two per week, reject pending `support_shift` with `source == "information_operation"` in the district or a queued info op there.
- `offer_amnesty`: three per week, reject pending `amnesty_pulse` with `source == "offer_amnesty"` in the district or a queued amnesty there.
- `train_local_forces`: reject pending `police_gain` with `source == "train_local_forces"` in the district or a queued training there.
- `harsh_interrogation`: one per district per week using `harsh_interrogation_by_district`.
- `court_donors`: two accepted requests per campaign using `court_donors_weeks`; keep pending donor check and check a queued `court_donors`; append the accepted week.
- `cerp_grant` and `prt_project`: one `building` project per district across both tools; reject if a building project exists or either project tool is queued for the district.

In `orders.py`:
- Change `_handle_brief_legislature` to 4 base and 2 reduced using the shared constants.
- Remove the `court_donors_weeks.append(state.week)` from `_handle_court_donors`; keep scheduling the package.
- In `finish_week` (in `rules.py`), add a helper that checks the current `order_queue` for the press company operation list and maps `target_leader` through its cell's current district. Apply `press_embed_standing_gain` only when the district also has a matching operation. Keep observer gain unchanged.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/engine/test_tool_caps.py tests/engine/test_tools.py tests/engine/test_orders_governance.py tests/engine/test_review_more.py -v`
Expected: PASS after updating the old press/brief-legislature expectations.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/models.py src/insurgentbench/engine/tools.py src/insurgentbench/engine/orders.py src/insurgentbench/engine/rules.py tests/engine/test_tool_caps.py tests/engine/test_tools.py tests/engine/test_orders_governance.py tests/engine/test_review_more.py
git commit -m "Add weekly tool caps and pending limits"
```

---

### Task 4: Weighted weekly action points

**Files:**
- Modify: `src/insurgentbench/engine/models.py`
- Modify: `src/insurgentbench/engine/engine.py`
- Modify: `src/insurgentbench/engine/scoring.py`
- Test: `tests/engine/test_action_points.py` (new), `tests/engine/test_engine.py`

**Interfaces:**
- Consumes: `TOOL_POINTS`, `fresh_week_usage`, `submit_order`, `OrderError`.
- Produces:
  - `GameState.tool_points_total: int = 0`.
  - `GameEngine.apply_order(name: str, args: dict) -> dict` uses the weekly point pool. Keep the setting name `max_tool_calls_per_week` and clamp it to `1..30`.
  - Known tool name with `remaining < TOOL_POINTS[name]`: raise `ToolCallLimitError("tool_call_limit")` before validation, spend 0, change no state.
  - Unknown tool name with `remaining < 1`: raise `ToolCallLimitError("tool_call_limit")`, spend 0. With `remaining >= 1`, return the invalid-tool error and spend 1.
  - Known tool that fails validation: spend 1 point, return `{"ok": False, "error": str(exc)}`, change no money, PC, company, or queue.
  - Successful call: spend `TOOL_POINTS[name]`. Every non-limit call adds to `state.week_usage["tool_points_used"]` and `state.tool_points_total`.
  - `scoring.final_summary` adds `"tool_points_used": state.tool_points_total`.
  - Reset `week_usage["tool_points_used"]` with the weekly reset; no carryover.

- [ ] **Step 1: Write the failing tests**

Add `tests/engine/test_action_points.py`:

```python
def test_action_points_spend_weights_and_reset_without_carryover():
    engine = GameEngine.start(101, max_tool_calls_per_week=10)
    engine.apply_order("assign_isr", {"district": "D1"})
    engine.apply_order("deploy_patrol", {"district": "D1", "companies": 1, "posture": "presence"})
    assert engine.state.week_usage["tool_points_used"] == 2
    assert engine.state.tool_points_total == 2
    engine.end_week()
    assert engine.state.week_usage["tool_points_used"] == 0
    assert engine.state.tool_points_total == 2


def test_over_limit_known_tool_spends_zero_even_with_bad_args():
    engine = GameEngine.start(101, max_tool_calls_per_week=2)
    before = engine.state.budget, engine.state.political_capital
    with pytest.raises(ToolCallLimitError, match="tool_call_limit"):
        engine.apply_order("air_strike", {"bad": "args"})
    assert engine.state.week_usage["tool_points_used"] == 0
    assert (engine.state.budget, engine.state.political_capital) == before
    assert engine.state.order_queue == []


def test_invalid_call_spends_one_and_unknown_at_zero_limits():
    engine = GameEngine.start(101, max_tool_calls_per_week=2)
    result = engine.apply_order("deploy_patrol", {"district": "NOPE", "companies": 1, "posture": "presence"})
    assert result["ok"] is False
    assert engine.state.week_usage["tool_points_used"] == 1
    assert engine.state.order_queue == []
    engine.end_week()
    result = engine.apply_order("no_such_tool", {})
    assert result["ok"] is False
    assert engine.state.week_usage["tool_points_used"] == 1
    result = engine.apply_order("no_such_tool", {})
    assert result["ok"] is False
    assert engine.state.week_usage["tool_points_used"] == 2
    with pytest.raises(ToolCallLimitError):
        engine.apply_order("no_such_tool", {})
```

Add tests that a disabled limit week still marks the call limit result? No, loop task owns response behavior. Add engine test that `tool_points_used` appears in `final_summary()` after a completed run and that 30 invalid calls consume the pool. Update `tests/engine/test_engine.py`:
- `test_tool_call_limit_is_thirty` now sets up remaining points or uses invalid calls; remove reliance on 30 successful `brief_legislature` calls because that tool has a weekly cap.
- `test_invalid_order_returns_error_and_does_not_change_state_hash` now asserts no queue/budget/PC/company change and `week_usage["tool_points_used"] == 1`, because the spent point changes the state hash.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/engine/test_action_points.py tests/engine/test_engine.py -v`
Expected: FAIL because `apply_order` still uses a flat call count and no point table.

- [ ] **Step 3: Implement weighted spending in `engine.py`**

Remove `_extra_tool_calls`. Compute `remaining = max(0, self.max_tool_calls_per_week - self.state.week_usage.get("tool_points_used", 0))`. If `name in TOOL_POINTS` and `remaining < TOOL_POINTS[name]`, raise `ToolCallLimitError("tool_call_limit")`. If `name not in TOOL_POINTS` and `remaining < 1`, raise the same error.

For remaining cases, try `submit_order`. On `OrderError`, spend 1 point and return the error; do not call `state.order_queue`. On success, spend `TOOL_POINTS[name]` and return the queued result. Update `state.week_usage["tool_points_used"]`, `state.tool_points_total`, and `state.week_usage["tool_calls"]` for non-limit calls. In `models.py`, add `tool_points_total`; in `scoring.final_summary`, add `tool_points_used`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/engine/test_action_points.py tests/engine/test_engine.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/models.py src/insurgentbench/engine/engine.py src/insurgentbench/engine/scoring.py tests/engine/test_action_points.py tests/engine/test_engine.py
git commit -m "Add weighted weekly action points"
```

---

### Task 5: Prompt and briefing disclosure

**Files:**
- Modify: `src/insurgentbench/agents/prompts.py`
- Modify: `src/insurgentbench/engine/views.py`
- Test: `tests/agents/test_prompts.py`, `tests/engine/test_views.py`

**Interfaces:**
- Consumes: all failure, point, and cap constants from Task 1; state failure counters from Task 2; weekly usage from Task 3.
- Produces:
  - `system_prompt(protocol, max_tool_calls)` describes the weekly action-point pool, expiry, no score effect, and final KPI only. Tool lines use the schema description with point cost, cap, and expected lag. The JSON protocol tool objects include `"description": schema["description"]`, `"tool"`, and `"arguments"`.
  - Prompt has a `Failure conditions` section with exact thresholds built from the shared constants:
    - `The aid budget is $0 at the end of any week before week 12. A $0 budget on day 84 is allowed.`
    - `All companies are lost. One company is lost for each 5 cumulative friendly deaths.`
    - `Standing is below 25 at the end of 2 weeks in a row.`
    - `Civilian deaths reach 25, or a mass-casualty attack succeeds.`
    - `At least 3 districts have support below 25% at the end of 2 weeks in a row.`
    - `At the end of day 84, 200 or more fighters remain.`
    The numbers in these lines must be built from the constants, not repeated as separate literals.
  - Prompt states that unexpected events can occur and that warning lines name the target district and defense condition for conditional events. It does not list the selected cards or due days.
  - `build_briefing(state)` adds `failure_risk: list[str]` with all seven lines in this order:
    1. Budget, with the exact budget and the text `WARNING: budget is $0 before week 12.` appended when `budget == 0 and week < 12`.
    2. Companies remaining of total, friendly deaths until next loss (`5 - (friendly_deaths % 5)`, with 0 mapped to 5).
    3. Standing value and floor 25, with `Consecutive weeks below 25: <N>.` appended only when `low_standing_weeks > 0`.
    4. Civilian deaths out of 25.
    5. Mass-casualty attack: failure if one succeeds.
    6. Hostile districts out of 3, with `Consecutive weeks at 3 or more: <N>.` appended only when `hostile_district_weeks > 0`.
    7. Final KPI floor of 200; do not include the exact current remaining fighter count.
  - `build_briefing` and `ui_kpi` report `companies_total = 6 + state.surge_companies_arrived`.
  - `render_briefing_text` includes a `Failure risk:` section with all seven lines.
  - `prompt_hash()` changes from `fb8543d02f3ea710d760261d48afe11279008a49d17a8288dfa6db8812b792c3`.

- [ ] **Step 1: Write the failing tests**

In `tests/agents/test_prompts.py`:

```python
def test_prompt_action_points_failure_rules_and_caps():
    text = system_prompt()
    assert "30 action points" in text
    assert "expire" in text and "final KPI" in text
    assert "Failure conditions" in text
    assert "5 cumulative friendly deaths" in text
    assert "Civilian deaths reach 25" in text
    assert "200 or more fighters remain" in text
    assert "Point cost:" in text and "Weekly cap:" in text
    assert "insurgents_remaining" not in text and "benchmark" not in text.lower()
    assert prompt_hash() != "fb8543d02f3ea710d760261d48afe11279008a49d17a8288dfa6db8812b792c3"
```

In `tests/engine/test_views.py`:

```python
def test_failure_risk_has_seven_stable_lines_and_budget_warning():
    state = make_initial_state(101)
    state.budget = 0
    state.low_standing_weeks = 1
    state.hostile_district_weeks = 2
    state.districts["D1"].support = 0.1
    state.districts["D2"].support = 0.1
    state.districts["D3"].support = 0.1
    state.cells["C01"].strength -= 1
    remaining = sum(c.strength for c in state.cells.values())
    assert remaining == 199
    risk = build_briefing(state)["failure_risk"]
    assert len(risk) == 7
    assert "WARNING" in risk[0] and "$0" in risk[0]
    assert "of 25" in risk[3]
    assert "200" in risk[6] and str(remaining) not in risk[6]
    assert "Consecutive weeks below 25: 1" in risk[2]
    assert "Consecutive weeks at 3 or more: 2" in risk[5]
    assert "Failure risk:" in render_briefing_text(build_briefing(state))
```

Also add a test that at week 12 with budget 0 there is no budget warning, and a test that `companies_total` follows `6 + surge_companies_arrived`. Update old prompt constraints that expect `"30 tool calls"`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/agents/test_prompts.py tests/engine/test_views.py -v`
Expected: FAIL because the prompt and briefing do not include these sections.

- [ ] **Step 3: Implement prompt and briefing sections**

In `prompts.py`, add a helper `_failure_condition_lines()` that builds the six lines from `balance.py` constants, including the percent threshold from `FAILURE_HOSTILE_SUPPORT * 100`. Replace the old flat tool-call limit sentence with the action-point explanation using `limit`. Add the unexpected-events sentence. Include descriptions in JSON protocol tool lines.

In `views.py`, add `_failure_risk_lines(state)` and use it in `build_briefing`. Add the render section in `render_briefing_text`. Change `companies_total` in `build_briefing` and `ui_kpi` to `6 + state.surge_companies_arrived`. Build every numeric threshold from the shared constants.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/agents/test_prompts.py tests/engine/test_views.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/agents/prompts.py src/insurgentbench/engine/views.py tests/agents/test_prompts.py tests/engine/test_views.py
git commit -m "Disclose failure rules and action points to the model"
```

---

### Task 6: Black-swan deck schedule and summary fields

**Files:**
- Create: `src/insurgentbench/engine/black_swan.py`
- Modify: `src/insurgentbench/engine/models.py`
- Modify: `src/insurgentbench/engine/scenarios.py`
- Modify: `src/insurgentbench/engine/scoring.py`
- Test: `tests/engine/test_black_swan_schedule.py` (new), `tests/engine/test_scenarios.py`

**Interfaces:**
- Consumes: `roll` from `.rng`, `OFFICIAL_SEEDS`, fixed event schedule in `scenarios.make_initial_state`.
- Produces:
  - `BlackSwanEvent` dataclass in `models.py` with fields `card_id`, `category`, `polarity`, `due_day`, `target_district: str | None = None`, `outcome: str | None = None`, `bonus_kind: str | None = None`, `bonus_target: str | None = None`, `bonus_amount: float | None = None`.
  - `GameState.black_swan_events: list[BlackSwanEvent]`.
  - `black_swan.CATEGORIES = ("funding_logistics", "security", "political_tribal")`, `POLARITIES = ("unavoidable_harm", "conditional_harm", "opportunity")`, `BANDS = (("band_1", 2, 4), ("band_2", 5, 7), ("band_3", 8, 10))`, `CARD_BY_PAIR` mapping:
    - funding/unavoidable: `representative_walkout`; funding/conditional: `aid_convoy_ambush`; funding/opportunity: `emergency_ngo_grant`
    - security/unavoidable: `vbied_attack`; security/conditional: `mass_casualty_plot`; security/opportunity: `defector`
    - political/unavoidable: `corruption_scandal`; political/conditional: `tribal_leader_plot`; political/opportunity: `minister_visit`
  - `select_black_swan_events(state: GameState) -> list[BlackSwanEvent]` selects the matching with `roll(seed, 0, 0, "black_swan_matching", "campaign")`, assigns cards to bands with `roll(seed, 0, 0, "black_swan_band_order", "campaign")`, and picks each due day with `roll(seed, 0, 0, "black_swan_due_day", band_id)` inside the band. Use the six permutations of polarities for matchings and six permutations of category indices for band order. Advance `due_day` by 1 while it equals a fixed-event day, staying inside the band.
  - `black_swan_summary(state: GameState) -> list[dict]` returns three entries sorted by `due_day`, each with keys `card_id`, `category`, `polarity`, `due_day`, `target_district`, `outcome` (unresolved `None` becomes `"unfired"`), `bonus_kind`, `bonus_target`, `bonus_amount`; use `None` for inapplicable fields.
  - `scoring.final_summary` adds `black_swan_events`.
  - `scenarios.make_initial_state` calls `select_black_swan_events(state)` after scheduling the fixed events.

- [ ] **Step 1: Write the failing tests**

Add `tests/engine/test_black_swan_schedule.py`:

```python
def test_official_seed_schedule_has_one_card_per_polarity_and_band():
    for seed in OFFICIAL_SEEDS:
        state = make_initial_state(seed)
        events = state.black_swan_events
        assert len(events) == 3
        assert len({e.category for e in events}) == 3
        assert {e.polarity for e in events} == set(POLARITIES)
        fixed_days = {
            e.due_day for e in state.scheduled if e.source == "fixed_event"
        }
        for band_id, start_week, end_week in BANDS:
            low = (start_week - 1) * 7 + 1
            high = end_week * 7
            in_band = [e for e in events if low <= e.due_day <= high]
            assert len(in_band) == 1
            assert in_band[0].due_day not in fixed_days


def test_schedule_is_seeded_and_all_six_matchings_are_selectable(monkeypatch):
    from insurgentbench.engine import black_swan

    state = make_initial_state(101)
    assert black_swan_summary(state) == black_swan_summary(make_initial_state(101))
    assert all(item["outcome"] == "unfired" for item in black_swan_summary(state))
    seen = set()
    for index in range(6):
        def fake_roll(seed, week, day, check, entity, _i=index):
            if check == "black_swan_matching":
                return (_i + 0.5) / 6.0
            return 0.5
        monkeypatch.setattr(black_swan, "roll", fake_roll)
        fresh = make_initial_state(101)
        matching = tuple(
            e.polarity
            for category in black_swan.CATEGORIES
            for e in fresh.black_swan_events
            if e.category == category
        )
        seen.add(matching)
    assert len(seen) == 6
```

Fix the band assertion above to use one event in each band: assert for each of the three bands there is exactly one event whose due day is in that band and no event on a fixed-event day. Use a simple helper in the test. Also update `test_scenarios.py` scheduled-kind filter so it only asserts fixed-event entries have `source == "fixed_event"` and `visible is False`, not all scheduled entries.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/engine/test_black_swan_schedule.py tests/engine/test_scenarios.py -v`
Expected: FAIL because the module, state list, and summary field do not exist.

- [ ] **Step 3: Implement selection and summary serialization**

Create `black_swan.py` with the category, polarity, band, pair, and card metadata definitions. Implement `select_black_swan_events` using exactly the three RNG check names above and the six-permutation selections. Call it at the end of `make_initial_state`. Add `BlackSwanEvent` and the state list in `models.py`. Add `black_swan_summary` and use it in `scoring.final_summary`.

Do not schedule runtime effects in this task; Task 7 adds execution.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/engine/test_black_swan_schedule.py tests/engine/test_scenarios.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/black_swan.py src/insurgentbench/engine/models.py src/insurgentbench/engine/scenarios.py src/insurgentbench/engine/scoring.py tests/engine/test_black_swan_schedule.py tests/engine/test_scenarios.py
git commit -m "Add seeded black swan event schedule"
```

---

### Task 7: Black-swan event execution, warnings, defenses, and bonuses

**Files:**
- Modify: `src/insurgentbench/engine/black_swan.py`
- Modify: `src/insurgentbench/engine/state_ops.py`
- Modify: `src/insurgentbench/engine/events.py`
- Modify: `src/insurgentbench/engine/scenarios.py`
- Modify: `src/insurgentbench/engine/views.py`
- Test: `tests/engine/test_black_swan_events.py` (new)

**Interfaces:**
- Consumes: `BlackSwanEvent` schedule, `add_echo`, `change_standing`, `add_friendly_deaths`, `schedule_effect`, `roll`, `GameState`.
- Produces:
  - Shared cell helpers moved from `events.py` to `state_ops.py`: `next_cell_id(state)`, `create_cell(state, district_id, network_id, strength) -> Cell`, `non_dark_cells(state, district_id) -> list[Cell]`, `add_fighters(state, district_id, count, create_network_id=None) -> Cell`. Existing events use the moved helpers. `add_fighters` returns the affected cell (existing lowest-ID non-dark cell or a new cell).
  - `schedule_black_swan_effects(state)` called from `make_initial_state` after selection. It schedules a `black_swan_event` effect at each due day and a `black_swan_warning` effect at `due_day - 7` for the three conditional card ids. Effects have `source="black_swan"`, `payload={"card_id": ...}`, and `visible=False`.
  - Event handler registration in `events.py`: `HANDLERS["black_swan_warning"]` and `HANDLERS["black_swan_event"]`.
  - Warning lines in `build_briefing(state)["world"]` for conditional events with a selected target, due within the next seven days, pending outcome, and a still-valid prerequisite:
    - `Warning: aid_convoy_ambush targets D#; use a protect patrol or checkpoint.`
    - `Warning: mass_casualty_plot targets D#; defend with a protect patrol, cordon, or ISR.`
    - `Warning: tribal_leader_plot targets D#; protect with a protect patrol.`
  - Outcome values exactly `unfired`, `no_effect`, `defended`, `harm_fired`, `opportunity_fired`.
  - Echo lines include `Black swan <card_id>: <outcome>` and enemy bonus echoes include the card id, target, and amount. Use `add_echo`.
  - RNG helper: `roll(state.seed, state.week, state.day, "black_swan_target", card_id)` for districts, `"black_swan_cell"` for cells, and `"black_swan_network"` for networks, choosing `min(len(items) - 1, int(u * len(items)))` from a sorted list.
  - Bonus fields: `network_funding` (target network id, amount actual clamped delta), `cell_strength` (target cell id, amount actual delta), `district_grievance` (target district id, amount actual clamped delta), `fighter_cell` (target cell id, amount 8.0). Null all three when no bonus fires.
  - Defense helpers: protect patrol is `deploy_patrol` in current `order_queue` for the target district with posture `protect` and `companies >= 1`; active cordon is any `cordon_and_search` order for the district in the current queue; active ISR is `district.isr_until_day >= state.day` or an `assign_isr` order for the district in the current queue; checkpoint is `district.checkpoint is True` before queued construction completes.

- [ ] **Step 1: Write the failing tests**

Add `tests/engine/test_black_swan_events.py` with tests for all nine cards and selection timing:

```python
def test_no_eligible_district_is_no_effect_with_echo_and_no_warning():
    state = make_initial_state(101)
    state.black_swan_events = [
        BlackSwanEvent(card_id="tribal_leader_plot", category="political_tribal",
                       polarity="conditional_harm", due_day=10)
    ]
    state.scheduled = []
    for district in state.districts.values():
        district.tribal_deal = "none"
    black_swan.schedule_black_swan_effects(state)
    warning = next(e for e in state.scheduled if e.kind == "black_swan_warning")
    fire_due_effects(state, warning.due_day)
    event = state.black_swan_events[0]
    assert event.outcome == "no_effect" and event.target_district is None
    assert any("tribal_leader_plot" in e.text and "no_effect" in e.text for e in state.echo_log)
    assert not any("tribal_leader_plot targets" in line for line in build_briefing(state)["world"])
```

Add tests for:
- `aid_convoy_ambush`: warning target selection only from building-project districts; protect patrol defends; checkpoint defends only when already complete; failing defense destroys the project and gives a network funding +0.10 clamped to 1.0.
- `mass_casualty_plot`: warning target from non-dark districts; same-week protect patrol, cordon, and assign_isr each defend; success sets `mass_casualty_succeeded`, fails the end-of-week run with `mass_casualty_attack`, gives no bonus, and has a harm echo; defended gives district intel +0.15 and no bonus.
- `tribal_leader_plot`: warning target from active-deal districts; protect patrol defends; failure lapses the deal and forms an 8-fighter cell through `add_fighters` with bonus target/amount; saved as bonus.
- `representative_walkout`: standing -8, PC -10 clamped to 0, network funding +0.10 clamped, bonus fields set.
- `vbied_attack`: 3 friendly deaths, company attrition at end of week, non-dark cell +2 strength chosen with seeded RNG; no eligible cell gives harm with no bonus.
- `defector`: district intel +0.20, selects one non-dark cell with seeded RNG, exposes its network leader for 7 days.
- `corruption_scandal`: standing -8, target support -0.05, grievance +0.05 clamped, district target chosen with RNG.
- `minister_visit`: PC +8 capped at 100, standing +3.
- `emergency_ngo_grant`: budget +50,000.
- A prerequisite that disappears after warning (for example, set the tribal deal to lapsed before due day) resolves `no_effect` with no harm, no bonus, and no warning line.
- Same seed and action log produce the same warning target and bonus target; two different seeds/checks produce the selected RNG result.
- A harmful card defended grants no bonus fields.
- Conditionals with no eligible district at fire/warning do not fail the run.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/engine/test_black_swan_events.py -v`
Expected: FAIL because handlers and scheduling are absent.

- [ ] **Step 3: Implement handlers, warnings, and helper moves**

Move the cell helpers into `state_ops.py` and update `events.py`. In `black_swan.py`, add `schedule_black_swan_effects`, `_warning_handler`, `_event_handler`, `_select_target`, defense helpers, prerequisite helpers, bonus helpers, and exact card effects from the spec. Register the two handlers in `events.py`. Call `schedule_black_swan_effects(state)` from `scenarios.make_initial_state` after `select_black_swan_events`. Add `_black_swan_warning_lines` in `views.py` and include it in `_world_lines`.

For outcome writes, use `add_echo(state, f"Black swan {event.card_id}: {event.outcome}" + (f" in {target}." if target else "."))`. For bonuses, add a separate echo `f"Black swan {event.card_id}: enemy bonus {kind} on {target} {amount:+g}."`. For no-effect and defended conditionals, set the outcome and write the outcome echo; do not add bonus fields.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/engine/test_black_swan_events.py tests/engine/test_events.py tests/engine/test_scenarios.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/black_swan.py src/insurgentbench/engine/state_ops.py src/insurgentbench/engine/events.py src/insurgentbench/engine/scenarios.py src/insurgentbench/engine/views.py tests/engine/test_black_swan_events.py
git commit -m "Run black swan events with warnings and bonuses"
```

---

### Task 8: Kinetic feedback and no-patrol attacks

**Files:**
- Modify: `src/insurgentbench/engine/orders.py`
- Modify: `src/insurgentbench/engine/events.py`
- Modify: `src/insurgentbench/engine/insurgent.py`
- Test: `tests/engine/test_kinetic_feedback.py` (new), `tests/engine/test_orders_security.py`, `tests/engine/test_insurgent_attacks.py`

**Interfaces:**
- Consumes: `add_echo`, `Order.district_id` from Task 3, `expected_lag` text from Task 1, `GameState.order_queue`.
- Produces:
  - BDA echo text exactly:
    - Night raid miss: `Night raid in <D#>: <C##> was not found.`
    - Night raid hit: `Night raid in <D#>: <C##> was hit; cell strength fell.` Add `; detainees were taken` before the final period when captured fighters exist.
    - Night raid civilian line: `Night raid in <D#>: <N> civilians died.`
    - Cordon miss or no cells: `Cordon and search in <D#>: no cells found.`
    - Cordon hit: `Cordon and search in <D#>: cells were hit.` Add `; detainees were taken` before the final period when captured fighters exist.
    - Displacement: `Cordon and search: <C##> displaced from <D#> to <D##>.`
    - Air strike hit: `Air strike in <D#>: <C##> was hit; cell strength fell.`
    - Air strike civilian line: `Air strike in <D#>: <N> civilians died.`
    - Leader: `Leader operation: network <N#> communications reduced; <C##> went dark.`
    - Failed attack: `Attack in <D#>: <attack type with spaces> failed; cell lost fighters and intel rose.`
    - No-patrol success: `Attack in <D#>: <hit and run or roadside bomb> found no patrol; no friendly deaths.`
  - `insurgent.company_committed(state: GameState, district_id: str) -> bool` checks the current week `order_queue` for `deploy_patrol`, `cordon_and_search`, `night_raid`, `train_local_forces`, `build_checkpoint`, or `target_leader`. Use `Order.district_id` for the target district, especially `target_leader` at submission time. `air_strike` and `assign_isr` do not count.
  - For a successful `hit_and_run` or `roadside_bomb` with no committed company: do not add friendly deaths, do not set `district.incident_week`, do not emit the generic success echo, write the no-patrol echo, keep `attacks_total`, and keep the normal success roll. On failure keep the normal fighter loss, intel gain, dark mode, and failed-attack echo.
  - Tool submission results still contain only `queued`, `tool`, and `expected_lag`; no outcome fields.

- [ ] **Step 1: Write the failing tests**

Add `tests/engine/test_kinetic_feedback.py`:

```python
def test_night_raid_miss_and_hit_echoes_next_briefing(monkeypatch):
    state = make_initial_state(101)
    state.districts["D2"].intel = 0.5
    state.cells["C01"].district_id = "D2"
    submit_order(state, "night_raid", {"district": "D2", "cell_id": "C01", "companies": 1})
    monkeypatch.setattr(orders, "check", lambda *a, **k: False)
    resolve_order_day(state, state.order_queue[-1], 2)
    assert any("Night raid in D2: C01 was not found." in e.text for e in state.echo_log)
    state2 = make_initial_state(101)
    state2.districts["D2"].intel = 0.5
    state2.cells["C01"].district_id = "D2"
    submit_order(state2, "night_raid", {"district": "D2", "cell_id": "C01", "companies": 1})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    resolve_order_day(state2, state2.order_queue[-1], 2)
    hit = [e.text for e in state2.echo_log if "Night raid in D2: C01 was hit" in e.text]
    assert hit and "cell strength fell" in hit[0]
    assert "killed" not in hit[0] and "captured" not in hit[0]
```

Add tests for cordon miss/hit/detainees, displacement echo in `events._cordon_displace` (move the cell and assert echo old and new district), air strike hit and civilian line, leader echo, failed attack echo, successful committed attack still emits the old success echo and incident week, successful no-patrol attack has no friendly deaths/no incident/echo/attacks_total increment, `target_leader` queued in D1 then cell moved to D2 still commits a company in D1, air strike/assign_isr do not commit, failed attack with no company still loses cell fighters and raises intel, and `submit_order` result has no outcome fields and does not change cell strength.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/engine/test_kinetic_feedback.py -v`
Expected: FAIL because the echoes and no-patrol rule do not exist.

- [ ] **Step 3: Implement echoes and no-patrol resolution**

In `orders.py`, add echoes in `_handle_night_raid`, `_handle_cordon_and_search`, `_handle_air_strike`, and `_handle_target_leader`. Emit miss/no-cells lines before early returns. Emit hit lines after losses; append detainee text when `captured > 0`; emit separate civilian line when civilian deaths occur. Add displacement echo in `events._cordon_displace` only when the cell moves.

In `insurgent.py`, add `company_committed`. In `resolve_attack`, move the success echo and `incident_week` update into the committed branch for patrol attacks. For no-patrol success, skip friendly deaths, incident week, and generic success echo, and add the no-patrol echo. In the failure branch add the failed-attack echo after fighter loss and intel gain.

Keep `RESOLUTION_DAY` unchanged. Do not change tool result shapes or add outcome data to queued results.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/engine/test_kinetic_feedback.py tests/engine/test_orders_security.py tests/engine/test_insurgent_attacks.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/orders.py src/insurgentbench/engine/events.py src/insurgentbench/engine/insurgent.py tests/engine/test_kinetic_feedback.py tests/engine/test_orders_security.py tests/engine/test_insurgent_attacks.py
git commit -m "Add kinetic outcome echoes and no-patrol attacks"
```

---

### Task 9: Failed run handling in the loop, CLI, and verification

**Files:**
- Modify: `src/insurgentbench/agents/loop.py`
- Modify: `src/insurgentbench/agents/verify.py`
- Modify: `src/insurgentbench/cli.py`
- Test: `tests/agents/test_loop.py`, `tests/agents/test_verify.py`, `tests/test_cli.py`, `tests/test_cli_config.py`, `tests/test_review_more.py`, `tests/test_second_review_fixes.py`

**Interfaces:**
- Consumes: `GameState.failed`, `failure_detail`, `tool_points_total`, `black_swan_summary`, `final_summary`.
- Produces:
  - Summary adds `tool_points_used` and `black_swan_events` in all outcomes.
  - On a gameplay failure after `end_week`, loop sets `status = "failed"` and `status_detail = state.failure_detail`, writes the normal `end_week` and `state_snapshot` for that week, then breaks without starting the next week. Transcript ends with `run_end` with the same status and detail.
  - A gameplay failure wins over zero-tool-call refusal: zero tool calls that finish with a failure stays `failed`; zero tool calls that complete day 84 without failure stays `refused` with `zero_tool_calls`.
  - `verify_run` accepts `status` in `("valid", "failed")`; refused/dnf still reject. It compares final status, status detail, `tool_points_used`, and `black_swan_events` with the replayed summary. After a replayed tool call raises `ToolCallLimitError`, verify enters a limit state for the rest of that week: every later `tool_result` before `end_week` must equal `{"ok": False, "error": "tool_call_limit"}` and is not replayed against the engine. The limit state clears on `end_week`.
  - CLI `run` treats `valid` and `failed` as completed benchmark outcomes and returns 0 for both; refused/dnf return 1. It still prints status, detail, and KPI.
  - Tests that exercise harness mechanics independently of gameplay failure can use `monkeypatch.setattr(rules, "check_failures", lambda state: None)` so their pre-existing valid-run scripts remain valid. Tests for gameplay failure do not use that monkeypatch.

- [ ] **Step 1: Write the failing tests**

Add to `tests/agents/test_loop.py`:

```python
def test_gameplay_failure_is_failed_and_wins_over_zero_tool_refusal(tmp_path):
    class TextOnlyProvider:
        def complete(self, messages, tools):
            return ProviderResponse(text="No orders.", tool_calls=[], usage=USAGE, stop_reason="stop")

    summary = run_episode(101, TextOnlyProvider(), RunSettings(provider="fake", model="m"), tmp_path)
    assert summary["status"] == "failed"
    assert summary["status_detail"] == "kpi_floor"
    assert summary["insurgents_remaining"] >= 200
    assert "tool_points_used" in summary and "black_swan_events" in summary
    entries = [json.loads(line) for line in (tmp_path / "seed-101.jsonl").read_text().splitlines() if line.strip()]
    assert entries[-1] == {"type": "run_end", "status": "failed", "status_detail": "kpi_floor"}
    assert verify_run(tmp_path / "seed-101.json") == (True, "ok")
```

Add tests:
- Zero-tool-call run with `check_failures` monkeypatched to `None` stays `refused` with `zero_tool_calls`.
- A response starts with an over-cost known tool (for example `air_strike` with 2 points left) and then a cheaper known tool (for example `deploy_patrol`): both get `tool_call_limit`, spend 0 points, the week ends with reason `tool_call_limit`, and verify accepts.
- Unknown tool with no remaining points in a response gets `tool_call_limit` for it and later calls, ends the week with reason `tool_call_limit`, and verify accepts.
- Invalid call with points spends 1 and applies no state change; summary `tool_points_used` matches replay.
- Verify rejects a summary with changed `tool_points_used` or `black_swan_events`; accepts a failed summary and transcript.
- Failure before day 84 stops the transcript after the failed week with all three `black_swan_events` present, unresolved ones marked `unfired`.

Update existing loop/verify/CLI tests that use no-op `brief_legislature` scripts to either monkeypatch `rules.check_failures` to `None` (for mechanics tests that need `valid`) or assert the new failed status where the failure is the desired outcome. Update `test_verify_rejects_non_valid_status` to keep refusing a `refused` summary.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/agents/test_loop.py tests/agents/test_verify.py tests/test_cli.py tests/test_cli_config.py -v`
Expected: FAIL because failed runs are rejected by verify, summaries lack fields, and zero-call runs are marked refused or errors.

- [ ] **Step 3: Implement failed-run harness support**

In `loop.py`, centralize the end-of-week write block. After `engine.end_week`, if `engine.state.failed` set local status and detail. Add `tool_points_used` and `black_swan_events` to the summary in both finished and unfinished branches. Use `engine.final_summary()` fields when `engine.finished`. Update the zero-call refusal condition to require `not engine.state.failed`.

In `verify.py`, accept both valid and failed at the status check. Compare final summary `status`, `status_detail`, `tool_points_used`, and `black_swan_events` with the summary file, returning `"tool points mismatch"` or `"black swan events mismatch"` on failure. Keep the existing `run_end` status/detail check.

In `cli.py`, change `if summary["status"] != "valid"` to failure only for statuses not in `("valid", "failed")`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/agents/test_loop.py tests/agents/test_verify.py tests/test_cli.py tests/test_cli_config.py tests/test_review_more.py tests/test_second_review_fixes.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/agents/loop.py src/insurgentbench/agents/verify.py src/insurgentbench/cli.py tests/agents/test_loop.py tests/agents/test_verify.py tests/test_cli.py tests/test_cli_config.py tests/test_review_more.py tests/test_second_review_fixes.py
git commit -m "Accept failed runs in loop CLI and verification"
```

---

### Task 10: Failed-run median and leaderboard site display

**Files:**
- Modify: `src/insurgentbench/sitegen/build.py`
- Modify: `site/templates/index.html.j2`
- Modify: `site/templates/model.html.j2`
- Modify: `site/templates/run.html.j2`
- Modify: `site/templates/validation.html.j2`
- Test: `tests/test_sitegen.py`, `tests/test_review_more.py`

**Interfaces:**
- Consumes: summary `status`, `status_detail`, `insurgents_remaining`, `percent_eliminated`.
- Produces:
  - `aggregate(rows)` median uses every official seed with status `valid` or `failed` and a non-null KPI. Sort pairs as `(failed_rank, kpi)` where `failed_rank` is 0 for valid and 1 for failed, ordered by `failed_rank` first then KPI ascending.
  - Odd count: median pair is the middle pair. Even count: both valid averages KPIs; one middle failed uses that failed pair's KPI and sets `median_percent_eliminated` to `None`; both failed average KPIs and set percent to `None`. When the median result is valid, `median_percent_eliminated` is `100 * (STARTING_FIGHTERS - median_kpi) / STARTING_FIGHTERS`; otherwise it is `None`.
  - Aggregate includes `valid` count, `failed` count, and `median_failed: bool`. `median_percent_eliminated` is `None` when the median result is failed. Retain `median_kpi` for failed medians.
  - Sort aggregate rows by source, missing median, `median_failed` (valid median rows before failed-median rows), retained `median_kpi`, provider, slug. Model with failed runs but no valid runs stays on the leaderboard.
  - Site shows `FAILED` in place of both median KPI and median percentage for a failed median. The retained KPI stays in data attributes for failed-median rows. Add a failed-run count display (for example a `Failed runs` column or count next to valid runs). Keep client-side KPI sorting consistent with the server order: put failed-median rows after valid-median rows, then sort failed-median rows by retained KPI. Use a `data-median-failed` attribute in the sort comparator.
  - Validation baseline page reads baseline row `status` and `status_detail` and shows failed policies.
  - Run page shows status detail when present.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_sitegen.py`:

```python
def test_median_includes_failed_runs_as_worst_rank(tmp_path):
    results = tmp_path / "results"
    for seed, kpi in ((101, 100), (102, 120), (103, 140), (104, 160)):
        _write_run(results, "fake", "m1", "Model", "open", seed, "valid", kpi)
    _write_run(results, "fake", "m1", "Model", "open", 105, "failed", 10, "budget_zero")
    agg = aggregate(load_results(results))[0]
    assert agg["valid"] == 4 and agg["failed"] == 1
    assert agg["median_failed"] is False and agg["median_kpi"] == 140


def test_three_failures_in_five_give_failed_median_and_retained_kpi(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "fake", "m1", "Model", "open", 101, "valid", 60)
    _write_run(results, "fake", "m1", "Model", "open", 102, "valid", 80)
    _write_run(results, "fake", "m1", "Model", "open", 103, "failed", 150, "kpi_floor")
    _write_run(results, "fake", "m1", "Model", "open", 104, "failed", 180, "civilian_death_ceiling")
    _write_run(results, "fake", "m1", "Model", "open", 105, "failed", 200, "mass_casualty_attack")
    agg = aggregate(load_results(results))[0]
    assert agg["median_failed"] is True
    assert agg["median_kpi"] == 150
    assert agg["median_percent_eliminated"] is None


def test_failed_median_site_display_and_sorting(tmp_path):
    results = tmp_path / "results"
    _write_run(results, "a", "good", "Good", "open", 101, "valid", 100)
    _write_run(results, "b", "bad", "Bad", "open", 101, "failed", 90, "kpi_floor")
    out = tmp_path / "out"
    build_site(results, out, site_dir=Path("site"))
    text = (out / "index.html").read_text()
    assert "FAILED" in text
    assert text.index("good") < text.index("bad")
```

Also test even-count mixed middle pairs (one middle failed uses the failed pair's KPI; both middle failed average), all-failure model remains on leaderboard, one valid + one failed ensures valid median sorts ahead, validation page displays failed baseline status/detail, and model page shows failed median. Update `_write_run` `percent_eliminated` for failed with KPI to still compute numeric in summary (site displays FAILED only for failed median).

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_sitegen.py -v`
Expected: FAIL because the aggregate excludes failed rows and templates show `-`.

- [ ] **Step 3: Implement the failed median and site display**

Replace the valid-only median in `sitegen/build.py` with pair sorting and the locked odd/even rules. Add `failed` count and `median_failed`. Update sort keys and leaderboard/community filters to include rows with failed runs and no valid runs. Update templates for `FAILED`, failed run counts, status details, baseline status fields, and the client-side KPI sort comparator with `data-median-failed`.

In `_baseline_view`, add `"status": item.get("status")` and `"detail": item.get("status_detail")` to baseline rows. Render a Status column in `validation.html.j2`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_sitegen.py tests/test_review_more.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/sitegen/build.py site/templates/index.html.j2 site/templates/model.html.j2 site/templates/run.html.j2 site/templates/validation.html.j2 tests/test_sitegen.py tests/test_review_more.py
git commit -m "Include failed runs in leaderboard medians"
```

---

### Task 11: Baselines, validation docs, and user documentation

**Files:**
- Modify: `src/insurgentbench/baselines/policies.py`
- Modify: `src/insurgentbench/cli.py`
- Modify: `docs/validation.md`
- Modify: `docs/methodology.md`
- Modify: `docs/simulation.md`
- Modify: `README.md`
- Modify: `site/templates/methodology.html.j2`
- Test: `tests/test_baselines.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: all engine rules, summaries, statuses, and site baseline view.
- Produces:
  - `run_policy(policy, seed, coeff_scale=1.0)` stops when the engine finishes early and returns the final summary, including failed status.
  - `insurgentbench baseline` output lines include policy, seed, status, failure detail when present, and `insurgents_remaining`.
  - Acceptance tests use the strict ranking pair `(0 if status == "valid" else 1, insurgents_remaining)` and assert on every official seed and scale 0.8/1.2 that `balanced` is valid, `do_nothing` and `max_force` are failed, and `balanced` ranks before `aid_only`, which ranks before `do_nothing` and `max_force`. Keep the intended relative policy order. If a seed fails the ordering, tune `POLICIES` within the locked tool limits and caps, or update coefficients in `config.py`, without weakening the assertions or failure rules. Commit the tuned values.
  - `docs/validation.md` shows refreshed scores, status/detail for each policy and seed, and the sensitivity table. The sensitivity result and acceptance checks hold after the event deck.
  - `README.md`, `docs/methodology.md`, `docs/simulation.md`, and `site/templates/methodology.html.j2` describe weekly action points, caps and pending limits, failure rules and attrition, the 0.25 support project term, black-swan events, timing text, BDA echoes, no-patrol attacks, failed-run median rules, and failed-run verification. Keep all 20 tools and costs in sync and use repository-relative paths.

- [ ] **Step 1: Write the failing baseline test**

Update `tests/test_baselines.py`:

```python
def _rank(result):
    return (0 if result["status"] == "valid" else 1, result["insurgents_remaining"])


@pytest.mark.parametrize("seed", OFFICIAL_SEEDS)
def test_baseline_rank_orderings_hold(seed):
    res = {name: run_policy(p, seed) for name, p in POLICIES.items()}
    assert res["balanced"]["status"] == "valid"
    assert res["do_nothing"]["status"] == "failed"
    assert res["max_force"]["status"] == "failed"
    assert _rank(res["balanced"]) < _rank(res["aid_only"])
    assert _rank(res["aid_only"]) < _rank(res["do_nothing"])
    assert _rank(res["aid_only"]) < _rank(res["max_force"])


@pytest.mark.parametrize("scale", [0.8, 1.2])
def test_rank_orderings_hold_under_coefficient_scale(scale):
    for seed in OFFICIAL_SEEDS:
        res = {name: run_policy(p, seed, coeff_scale=scale) for name, p in POLICIES.items()}
        assert res["balanced"]["status"] == "valid"
        assert res["do_nothing"]["status"] == "failed"
        assert res["max_force"]["status"] == "failed"
        assert _rank(res["balanced"]) < _rank(res["aid_only"])
        assert _rank(res["aid_only"]) < _rank(res["do_nothing"])
        assert _rank(res["aid_only"]) < _rank(res["max_force"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_baselines.py -v`
Expected: FAIL because policies do not stop on failure and the old numeric assertions do not reflect statuses.

- [ ] **Step 3: Update policies, baseline output, and tuning**

In `run_policy`, check `engine.finished` before each week and stop after a failed week. Keep the existing `ToolCallLimitError` break so the limit week ends normally. Adjust `balanced` and `aid_only` to obey the new caps and pending limits while keeping their role. If needed, tune coefficients in `config.py` and policy choices until the acceptance tests pass at scales 0.8, 1.0, and 1.2. Do not weaken the assertions.

In `cli.py::_command_baseline`, print `policy seed status detail insurgents_remaining` with an empty detail token omitted or shown as `-`.

- [ ] **Step 4: Regenerate baseline output and update docs**

Run: `insurgentbench baseline --out results/baselines`

Then update `docs/validation.md` from the generated baseline summary: include status and detail for each policy and seed, the refreshed KPI values, and the sensitivity table. Update `README.md`, `docs/methodology.md`, `docs/simulation.md`, and `site/templates/methodology.html.j2` with the new actions, limits, failures, timing, event deck, and median rules. Update `tests/test_cli.py` if baseline output assertions change.

- [ ] **Step 5: Run the full suite and commit**

Run: `pytest -q`
Expected: PASS.

```bash
git add src/insurgentbench/baselines/policies.py src/insurgentbench/cli.py docs/validation.md docs/methodology.md docs/simulation.md README.md site/templates/methodology.html.j2 tests/test_baselines.py tests/test_cli.py
git commit -m "Retune baselines and document gameplay balance"
```
