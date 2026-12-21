# InsurgentBench Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build InsurgentBench v1: a deterministic 12-week counterinsurgency engine, a provider-neutral agent harness, scripted baselines, a CLI with human play, a static leaderboard site, and documentation in Simplified Technical English.

**Architecture:** A pure Python engine in `src/insurgentbench/engine/` owns the state, seeded rolls, the 20 tool orders, the rule-based insurgent policy, and the daily resolution. A harness in `src/insurgentbench/agents/` runs any provider through one weekly prompt loop and writes replayable transcripts. Baselines, CLI, and a Jinja2 static site consume the same engine and result files.

**Tech Stack:** Python 3.12 or later, `httpx`, `jinja2`, `pytest`, `argparse`.

**Spec:** `docs/superpowers/specs/2026-12-21-insurgentbench-design.md`

## Global Constraints

- Python 3.12 or later. Runtime dependencies: `httpx` and `jinja2` only. Dev dependency: `pytest`.
- License: Apache-2.0.
- The engine is pure and deterministic. Randomness comes only from `engine/rng.py`.
- No LLM judge in scoring. The KPI is `insurgents_remaining` = `S_final`, the sum of active cell strengths at the end of day 84. Lower is better.
- 12 weeks of 7 days = 84 days. Official seeds: 101, 102, 103, 104, 105. 9 districts. 10 starting cells. 200 starting fighters.
- Exactly 20 tools. At most 30 tool calls per week. A week ends on a plain-text assistant message with no tool calls.
- User-facing docs, CLI help, and commit messages follow the ste-writing skill. Code, identifiers, and commands do not.
- All paths in docs, code, and configuration are relative to the repository root. No file contains a home-directory path.
- `AGENTS.md` is created at the end of implementation with the coding agent `init` command. It must not name the development harness.
- Engine modules import `check` and `roll` directly from `.rng`. Tests patch the name in the module under test.
- The repository root is the current working directory. Every path below is relative to it.

## Review Focus

These input classes and failure modes are likely to break a user or a reviewer. Each one has a test in the task named here.

1. **Hostile or malformed tool arguments.** Wrong types, extra keys, negative or NaN numbers, unknown district or cell IDs. Expected: a plain error result, no state change, and the call still counts toward the 30-call limit. Tests: Task 5 and Task 17.
2. **A model that stalls or never ends the week.** Empty replies, 31 calls in one week, repeated protocol errors, or a tool-call loop. Expected: the week still ends or the run becomes DNF, with a finite run time. Tests: Task 13, Task 17, and Task 19.
3. **Provider refusals and content filters.** A refusal stop reason, a content filter finish reason, or zero tool calls in all 12 weeks. Expected: a saved transcript and a `refused` status, not a crash. Tests: Task 16 and Task 17.
4. **Clock and date boundaries.** Week 12 on day 84, fixed events on days 42 and 56, the provocation on a seed week from 4 to 8, and effects due after day 84. Expected: events fire on the right day, and effects due after day 84 never fire. Test: Task 13.
5. **Tampered or mismatched result files.** Edited KPI, edited tool result, truncated transcript, or a different seed. Expected: `verify` fails with a plain message. Tests: Task 18.

---

### Task 1: Package scaffold and tooling

**Files:**
- Create: `pyproject.toml`
- Create: `LICENSE`
- Create: `.gitignore`
- Create: `src/insurgentbench/__init__.py`
- Test: `tests/test_package.py`

**Interfaces:**
- Consumes: nothing.
- Produces: branch `feat/implementation`, installable package `insurgentbench`, `insurgentbench.__version__ == "0.1.0"`, `pytest` configuration, Apache-2.0 license.

- [ ] **Step 1: Create the implementation branch**

Run from the repository root on `main`:

```bash
git switch main
git pull --ff-only origin main
git switch -c feat/implementation
```

Expected: `git branch --show-current` prints `feat/implementation`.

- [ ] **Step 2: Write the failing test**

```python
# tests/test_package.py
import insurgentbench

def test_version():
    assert insurgentbench.__version__ == "0.1.0"
```

- [ ] **Step 3: Run the test to verify it fails**

Run: `pytest tests/test_package.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'insurgentbench'`.

- [ ] **Step 4: Create the package files**

`pyproject.toml`: setuptools build backend, name `insurgentbench`, version `0.1.0`, `requires-python = ">=3.12"`, `license = "Apache-2.0"`, `license-files = ["LICENSE"]`, dependencies `httpx>=0.27` and `jinja2>=3.1`, optional dependency group `dev = ["pytest>=8"]`, and pytest `testpaths = ["tests"]`. Do not add the console script yet; Task 18 adds it.

`LICENSE`: the full Apache License 2.0 text.

`.gitignore`: `__pycache__/`, `.pytest_cache/`, `.venv/`, `*.egg-info/`, `.env`, `site/dist/`.

`src/insurgentbench/__init__.py`: `__version__ = "0.1.0"`.

- [ ] **Step 5: Install and run the test**

Run: `python -m pip install -e ".[dev]"` then `pytest tests/test_package.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml LICENSE .gitignore src/insurgentbench/__init__.py tests/test_package.py
git commit -m "Add package scaffold and license"
```

---

### Task 2: Core data model, coefficients, and state hash

**Files:**
- Create: `src/insurgentbench/engine/__init__.py`
- Create: `src/insurgentbench/engine/config.py`
- Create: `src/insurgentbench/engine/models.py`
- Create: `src/insurgentbench/engine/scoring.py`
- Test: `tests/engine/test_models.py`

**Interfaces:**
- Consumes: nothing.
- Produces: all dataclasses, `Coeffs`, `OFFICIAL_SEEDS`, and `state_hash(state) -> str`.

Use these dataclasses in `models.py`:

```python
@dataclass
class Company: id: str; busy_until_day: int = 0

@dataclass
class Project:
    id: str; district_id: str; kind: str; source: str  # "cerp" | "prt"
    started_day: int; completes_day: int; cost: int
    status: str = "building"  # building | complete | destroyed

@dataclass
class Grudge:
    week: int; district_id: str; op_type: str; expires_week: int

@dataclass
class Network:
    id: str; name: str; kind: str  # rural | urban | clan
    commander_quality: float; funding: float; sanctuary: float; comms_tier: str
    grudge: list[Grudge] = field(default_factory=list)
    pending_retaliation_day: int | None = None
    commander_down_until_day: int = 0
    leader_exposed_until_day: int = 0
    used_mass_casualty: bool = False

@dataclass
class Cell:
    id: str; network_id: str; district_id: str
    strength: int; funding: float; leader_quality: float
    safe_houses: int; activity: float; morale: float = 0.6
    mode: str = "active"  # active | warned | dark | dispersed
    dark_until_day: int = 0; last_hit_week: int = -99; last_moved_week: int = 0

@dataclass
class District:
    id: str; name: str; row: int; col: int; terrain: str; majority_group: str
    population: int; economy: float; support: float; grievance: float
    police: float; admin_presence: float; intel: float
    isr_until_day: int = 0; checkpoint: bool = False; wall: bool = False
    tribal_deal: str = "none"  # none | negotiating | active | lapsed
    tribal_deal_next_payment_day: int = 0; tribal_missed_payments: int = 0
    last_raid_week: int = -99; incident_week: int = -1; press_embed: bool = False

@dataclass
class ScheduledEffect:
    due_day: int; source: str; source_week: int; kind: str
    district_id: str | None = None; payload: dict = field(default_factory=dict)
    status: str = "pending"  # pending | fired | reversed | cancelled
    visible: bool = True

@dataclass
class PlannedAttack:
    day: int; cell_id: str; network_id: str; district_id: str
    attack_type: str; target_kind: str; project_id: str | None = None
    is_counterattack: bool = False; source_week: int = 0

@dataclass
class Order: tool: str; args: dict; week: int
@dataclass
class EchoEntry: day: int; week: int; text: str
@dataclass
class AuditEntry: week: int; day: int; check: str; entity_id: str; chance: float; roll: float; success: bool

@dataclass
class Stats:
    civilian_deaths: int = 0; friendly_deaths: int = 0
    fighters_killed: int = 0; fighters_captured: int = 0
    fighters_recruited: int = 0; fighters_demobilized: int = 0
    attacks_total: int = 0; aid_spent: int = 0
```

`GameState` fields: `seed`, `coeffs`, `day=1`, `week=1`, `finished=False`, `budget=500_000`, `political_capital=50.0`, `standing=50.0`, `attitudes` (default 50.0 for `coalition`, `neighbor`, `donors`, `press`), `companies`, `districts`, `networks`, `cells`, `projects`, `scheduled`, `planned_attacks`, `order_queue`, `week_usage` (default `{"isr_used": 0, "strikes_used": 0, "tool_calls": 0}`), `last_patrols` (`dict[str, dict[str, int]]`), `stats`, `echo_log`, `audit_log`, `history`, `snapshots`, `report_history`, `notebook=""`, `detainees`, `legislature_briefed_weeks`, `court_donors_weeks`, `review_failed=False`, `pressure_neighbor_succeeded=False`, `observers_until_day=0`, `foreign_funding_boost_until_day=0`, `surge_companies_arrived=0`.

`config.py` holds these module constants and a `Coeffs` dataclass:

- `OFFICIAL_SEEDS = (101, 102, 103, 104, 105)`, `TOTAL_DAYS = 84`, `WEEKS = 12`, `DAYS_PER_WEEK = 7`, `STARTING_FIGHTERS = 200`.
- Starting values: `STARTING_BUDGET = 500_000`, `STARTING_PC = 50.0`, `STARTING_STANDING = 50.0`, `STARTING_COMPANIES = 6`.
- Tool costs: `CHECKPOINT_COST = 10_000`, `WALL_COST = 40_000`, `TRIBAL_START_COST = 20_000`, `TRIBAL_PAYMENT_COST = 10_000`, `AMNESTY_COST = 15_000`, `INFO_OP_COST = 10_000`, `CASH_FOR_WORK_COST = 25_000`, `SMALL_GRANT_COST = 15_000`, `SEEDS_TOOLS_COST = 10_000`, `PRT_COSTS = {"school": 50_000, "clinic": 80_000, "water": 100_000, "road": 120_000, "power": 150_000}`, `AIR_STRIKE_PC = 5`, `PRESSURE_NEIGHBOR_PC = 10`, `SURGE_PC = 20`.
- Helper constants: `COMMS_TIERS = ("none", "courier", "phone", "encrypted")`, `ATTACK_TYPES = ("hit_and_run", "roadside_bomb", "assassination", "project_attack", "intimidation", "mass_casualty")`, `TERRAINS = ("urban", "rural", "highland", "river_valley")`, `GROUPS = ("lowland", "highland", "river")`.
- `Coeffs`: a dataclass with float fields for every tunable weight. Include at least `patrol_presence=0.15`, `patrol_protect=0.25`, `patrol_recon=0.05`, `police_pressure=0.25`, `checkpoint_pressure=0.10`, `wall_pressure=0.15`, `isr_pressure=0.10`, `recent_raid_pressure=0.30`, `tribal_deal_pressure=0.20`, `attack_base=0.25`, `attack_pressure=0.7`, `attack_cap=0.85`, `relocate_min_pressure=0.5`, `relocate_gap=0.2`, `relocate_base=0.3`, `relocate_slope=0.5`, `relocate_cap=0.8`, `dark_base=0.4`, `dark_slope=0.4`, `disperse_min_strength=30.0`, `disperse_min_pressure=0.4`, `disperse_chance=0.5`, `retaliation_min_strength=15.0`, `retaliation_quality_cut=0.7`, `strength_divisor=25.0`, `security_mitigation=0.6`, `support_bonus=0.2`, `comms_base=0.10`, `comms_isr=0.25`, `comms_intel=0.10`, `encrypted_exposure_factor=0.5`. Add other tunable weights the later tasks need. Add `scaled(self, factor: float) -> Coeffs`, which returns a copy with every field multiplied by `factor`.

`scoring.py`: `state_hash(state) -> str` computes SHA-256 over canonical JSON of the full state (`dataclasses.asdict`, `sort_keys=True`, compact separators).

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_models.py
from insurgentbench.engine.models import GameState
from insurgentbench.engine.config import Coeffs
from insurgentbench.engine.scoring import state_hash

def test_state_hash_is_stable_and_sensitive():
    a, b = GameState(seed=1), GameState(seed=1)
    assert state_hash(a) == state_hash(b)
    b.budget -= 1
    assert state_hash(a) != state_hash(b)

def test_coeffs_scale():
    c = Coeffs()
    assert c.scaled(0.8).attack_base == pytest.approx(c.attack_base * 0.8)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `config.py`, `models.py`, and `scoring.py`**

Use the fields and values above. Keep `Coeffs` frozen.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_models.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine tests/engine/test_models.py
git commit -m "Add engine data model, coefficients, and state hash"
```

---

### Task 3: Seeded rolls, audit log, and state helpers

**Files:**
- Create: `src/insurgentbench/engine/rng.py`
- Create: `src/insurgentbench/engine/state_ops.py`
- Test: `tests/engine/test_rng.py`

**Interfaces:**
- Consumes: `GameState`, `AuditEntry`, `ScheduledEffect`, `Grudge` from Task 2.
- Produces:
  - `roll(seed: int, week: int, day: int, check: str, entity_id: str) -> float`
  - `check(state: GameState, check_name: str, entity_id: str, chance: float) -> bool`
  - `schedule_effect(state, due_day: int, source: str, kind: str, district_id: str | None = None, payload: dict | None = None, visible: bool = True) -> ScheduledEffect`
  - `add_echo(state, text: str) -> None`
  - `add_grudge(state, network_id: str, district_id: str, op_type: str) -> None`
  - `add_civilian_deaths(state, district_id: str, n: int) -> None`
  - `add_friendly_deaths(state, n: int) -> None`
  - `week_end_day(state) -> int` returns `state.week * 7`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_rng.py
def test_roll_is_deterministic_and_in_range():
    a = roll(101, 1, 1, "attack", "C01")
    assert a == roll(101, 1, 1, "attack", "C01")
    assert 0.0 <= a < 1.0
    assert a != roll(102, 1, 1, "attack", "C01")

def test_check_logs_audit_entry():
    s = GameState(seed=101)
    assert check(s, "always", "C01", 1.0) is True
    assert check(s, "never", "C01", 0.0) is False
    assert [e.check for e in s.audit_log] == ["always", "never"]
```

Also test `schedule_effect` appends a pending effect with the given fields, `add_echo` appends an `EchoEntry` with the current day and week, `add_grudge` appends a `Grudge` with `expires_week == state.week + 4`, and `add_civilian_deaths` raises `stats.civilian_deaths`, lowers `support`, raises `grievance`, lowers `standing`, and sets `district.incident_week = state.week`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_rng.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the two modules**

`roll`: hash the UTF-8 string `f"{seed}:{week}:{day}:{check}:{entity_id}"` with SHA-256. Use the first 8 bytes as a big-endian integer divided by `2**64`.

`check`: clamp `chance` to 0 through 1, call `roll(state.seed, state.week, state.day, check_name, entity_id)`, set `success = u < chance`, append `AuditEntry`, return `success`.

`add_civilian_deaths`: add to `stats.civilian_deaths`, set `support = max(0.0, support - 0.04 * n)`, set `grievance = min(1.0, grievance + 0.05 * n)`, set `standing = max(0.0, standing - 1.5 * n)`, set `incident_week = state.week`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_rng.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/rng.py src/insurgentbench/engine/state_ops.py tests/engine/test_rng.py
git commit -m "Add seeded rolls and state helpers"
```

---

### Task 4: Scenario generation

**Files:**
- Create: `src/insurgentbench/engine/scenarios.py`
- Test: `tests/engine/test_scenarios.py`

**Interfaces:**
- Consumes: Tasks 2 and 3.
- Produces: `PROVINCE_NAME`, `DISTRICTS` (ordered list of district definitions), `make_initial_state(seed: int, coeffs: Coeffs | None = None) -> GameState`, `neighbors(state, district_id: str) -> list[str]`.

Use these fixed names and values:

- Province: `Veyra`. Groups: `lowland`, `highland`, `river`. Networks: `N1` `Rural Network` (4 cells, comms `courier`), `N2` `Urban Network` (4 cells, comms `phone`), `N3` `Clan Militia` (2 cells, comms `courier`).
- Districts in row-major order:

| id | name | row, col | terrain | group | population |
|---|---|---|---|---|---|
| D1 | Greyford | 0, 0 | rural | lowland | 22,000 |
| D2 | Highspire | 0, 1 | highland | highland | 18,000 |
| D3 | Cindervale | 0, 2 | highland | highland | 16,000 |
| D4 | Brackwater | 1, 0 | river_valley | river | 30,000 |
| D5 | Aldermere | 1, 1 | urban | river | 70,000 |
| D6 | Eastwatch | 1, 2 | urban | lowland | 45,000 |
| D7 | Fallowfield | 2, 0 | rural | lowland | 25,000 |
| D8 | Ironbridge | 2, 1 | urban | river | 50,000 |
| D9 | Dunhollow | 2, 2 | rural | highland | 24,000 |

Rules:

- Adjacency is orthogonal. `neighbors` returns adjacent district IDs in ID order.
- All per-seed values use `roll(seed, 0, 0, "<field>", "<entity>")` from `rng.py`.
- District starting ranges: `support` 0.35 to 0.60, `economy` 40 to 65, `police` 0.15 to 0.30, `admin_presence` 0.35 to 0.65, `intel` 0.15 to 0.30, `grievance` 0.20 to 0.35.
- Network starting ranges: `commander_quality` 0.5 to 0.8, `funding` 0.4 to 0.6, `sanctuary` 0.3 to 0.5.
- 10 cells `C01` to `C10`: N1 owns `C01` to `C04`, N2 owns `C05` to `C08`, N3 owns `C09` and `C10`. Place each cell in a district that fits its network: N1 in `rural`, `river_valley`, or `highland`; N2 in `urban`; N3 in `rural` or `highland`. Each district holds at least one cell only if the seed roll says so; it is fine for some districts to start empty.
- Cell strength: generate weights `0.7 + 0.6 * roll(...)`, scale to a total of 200, and fix rounding so the total is exactly 200. Each cell starts with at least 10 fighters.
- Other cell fields: `funding` = network `funding`, `leader_quality` 0.4 to 0.8, `safe_houses` 1 to 3, `activity` 0.5 to 0.8, `mode="active"`.
- Companies: 6, ids `"1"` to `"6"`, `busy_until_day=0`.
- `attitudes`: each of the 4 actors starts at 50.0.
- Fixed events in `state.scheduled`: `fixed_donor_conference` at day 42, `fixed_budget_review` at day 56, `fixed_neighbor_provocation` at `(provocation_week - 1) * 7 + 3` where `provocation_week = 4 + (seed % 5)`. All have `source="fixed_event"` and `visible=False`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_scenarios.py
def test_initial_state_invariants():
    s = make_initial_state(101)
    assert len(s.districts) == 9
    assert sum(d.population for d in s.districts.values()) == 300_000
    assert len(s.cells) == 10 and list(s.cells)[0] == "C01"
    assert sum(c.strength for c in s.cells.values()) == 200
    assert len(s.companies) == 6 and s.budget == 500_000

def test_seed_changes_layout_but_not_rules():
    a, b = make_initial_state(101), make_initial_state(102)
    assert {c.district_id for c in a.cells.values()} != {c.district_id for c in b.cells.values()} or \
           (a.districts["D1"].support != b.districts["D1"].support)

def test_provocation_week_is_in_range():
    for seed in OFFICIAL_SEEDS:
        ev = [e for e in make_initial_state(seed).scheduled if e.kind == "fixed_neighbor_provocation"][0]
        week = (ev.due_day - 3 + 6) // 7
        assert 4 <= week <= 8
```

Also test determinism (two calls with the same seed give the same `state_hash`) and that `neighbors` returns orthogonal neighbors in ID order.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_scenarios.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `scenarios.py`**

Implement the tables and rules above. Do not use global random state.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_scenarios.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/scenarios.py tests/engine/test_scenarios.py
git commit -m "Add scenario generation for Veyra province"
```

---

### Task 5: Tool schemas and order submission

**Files:**
- Create: `src/insurgentbench/engine/tools.py`
- Test: `tests/engine/test_tools.py`

**Interfaces:**
- Consumes: Tasks 2 to 4.
- Produces:
  - `TOOL_NAMES: tuple[str, ...]` with exactly 20 names.
  - `tool_schemas() -> list[dict]`. Each dict has `name`, `description`, and `parameters` (JSON Schema object with `type`, `properties`, `required`, `additionalProperties: False`).
  - `class OrderError(ValueError)`.
  - `submit_order(state: GameState, name: str, args: dict) -> dict`. Returns `{"status": "queued", "tool": name, "expected_lag": str}`. Raises `OrderError` with a short plain message. It validates, reserves costs, and appends an `Order` to `state.order_queue`. It never resolves effects.

The 20 names and constraints:

| tool | parameters | reservation and checks | expected_lag |
|---|---|---|---|
| `deploy_patrol` | `district` str, `companies` int 1 to 3, `posture` enum presence/protect/recon | that many idle companies busy until `week_end_day` | `"none"` |
| `cordon_and_search` | `district`, `companies` int 2 or more | idle companies busy unchanged | `"1 to 2 weeks"` |
| `night_raid` | `district`, `cell_id`, `companies` int default 1 (1 to 2) | idle companies busy | `"2 to 4 weeks"` |
| `target_leader` | `cell_id` | cell exists. High intel: district `intel >= 0.7` or network `leader_exposed_until_day >= state.day`. 1 idle company busy | `"3 to 4 weeks"` |
| `air_strike` | `district`, `cell_id` | cell is in district. ISR active in district or `intel >= 0.7`. `week_usage["strikes_used"] < 1`. `political_capital >= AIR_STRIKE_PC` | `"2 to 4 weeks"` |
| `assign_isr` | `district` | `week_usage["isr_used"] < 2` | `"none"` |
| `build_checkpoint` | `district`, `kind` enum checkpoint/wall | cost `CHECKPOINT_COST` or `WALL_COST`. 1 idle company for 1 week (checkpoint) or 2 weeks (wall). Reject if that structure already exists or is already queued for the district | `"1 to 2 weeks"` |
| `harsh_interrogation` | `district` | at least one detainee in the district | `"2 to 4 weeks"` |
| `tribal_engagement` | `district` | budget `>= TRIBAL_START_COST`. Deal is `none` or `lapsed`. Not already queued for the district | `"2 weeks"` |
| `cerp_grant` | `district`, `project` enum cash_for_work/small_grant/seeds_tools | cost 25,000 / 15,000 / 10,000 | `"1 week"` |
| `prt_project` | `district`, `kind` enum school/clinic/water/road/power | cost from `PRT_COSTS` | `"3 to 4 weeks"` |
| `train_local_forces` | `district` | 1 idle company busy for 2 weeks | `"2 to 3 weeks"` |
| `offer_amnesty` | `district` | cost `AMNESTY_COST` | `"2 to 3 weeks"` |
| `information_operation` | `district`, `theme` enum security/development/amnesty/enemy_atrocities | cost `INFO_OP_COST` | `"1 to 2 weeks"` |
| `press_embed` | `district` | not already embedded this week and not queued | `"end of week"` |
| `brief_legislature` | `focus` enum progress/costs/threats | none | `"none"` |
| `request_surge` | `companies` int 2 or 3 | `SURGE_PC` political capital. Reject if `review_failed`, if a surge has arrived, or if a pending `surge_approval` or `surge_arrival` exists | `"3 to 4 weeks"` |
| `court_donors` | none | reject if a pending `donor_package` exists | `"2 to 3 weeks"` |
| `pressure_neighbor` | none | `PRESSURE_NEIGHBOR_PC` political capital. Reject if a pending `neighbor_pressure` exists | `"2 to 4 weeks"` |
| `invite_observers` | none | reject if `observers_until_day >= state.day` or an invite is pending | `"3 weeks"` |

Common checks:

- `state.finished` rejects with `"The campaign is over."`
- Unknown tool rejects with `"Unknown tool."`
- Unknown district or cell rejects with `"Unknown district."` or `"Unknown cell."`.
- Each parameter must pass a strict type check: `int` values must be `int` and not `bool`; floats are rejected for ints; extra keys are rejected; NaN and infinity are rejected. Missing required keys are rejected.
- On success: deduct money and political capital, set `busy_until_day` for reserved companies, increment `week_usage["isr_used"]` or `strikes_used`, append the `Order`, and return the result dict.
- Do not count `tool_calls` here. `GameEngine.apply_order` counts tool calls.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_tools.py
def test_exactly_twenty_tools():
    assert len(TOOL_NAMES) == 20
    assert [s["name"] for s in tool_schemas()] == list(TOOL_NAMES)
    assert all(s["description"] and s["parameters"]["type"] == "object" for s in tool_schemas())

def test_submit_order_reserves_budget_and_company():
    s = make_initial_state(101)
    r = submit_order(s, "deploy_patrol", {"district": "D1", "companies": 2, "posture": "protect"})
    assert r["status"] == "queued"
    assert s.companies[0].busy_until_day == 7 and s.companies[1].busy_until_day == 7
    assert s.order_queue[-1].tool == "deploy_patrol"

@pytest.mark.parametrize("args", [
    {"district": "D1", "companies": 2, "posture": "protect", "extra": 1},
    {"district": "D1", "companies": -1, "posture": "protect"},
    {"district": "D1", "companies": True, "posture": "protect"},
    {"district": "NOPE", "companies": 1, "posture": "protect"},
])
def test_bad_args_rejected_without_state_change(args):
    s = make_initial_state(101)
    before = state_hash(s)
    with pytest.raises(OrderError):
        submit_order(s, "deploy_patrol", args)
    assert state_hash(s) == before
```

Also test: budget rejection, political capital rejection, ISR limit of 2 per week, strike limit of 1 per week, and that a third company order fails after two companies are already busy.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_tools.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `tools.py`**

Write one small validator and one handler per tool. Keep the tool descriptions plain and state the expected lag in each description.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_tools.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/tools.py tests/engine/test_tools.py
git commit -m "Add 20 tool schemas and order submission"
```

---

### Task 6: Briefing views and estimates

**Files:**
- Create: `src/insurgentbench/engine/views.py`
- Test: `tests/engine/test_views.py`

**Interfaces:**
- Consumes: Tasks 2 to 4.
- Produces:
  - `build_briefing(state: GameState) -> dict`
  - `estimate_cell(state: GameState, cell: Cell) -> dict | None`
  - `render_briefing_text(briefing: dict) -> str`
  - `weekly_report_text(state: GameState) -> str`
  - `snapshot(state: GameState) -> dict`

`build_briefing` returns a JSON-serializable dict with these keys: `week`, `day`, `days_left`, `budget`, `political_capital`, `standing_label`, `companies_ready`, `companies_total`, `casualties` (`civilian_deaths`, `friendly_deaths`), `districts`, `cells`, `echo`, `threat`, `world`.

- District rows: `id`, `name`, `terrain`, `majority_group`, `population`, `economy`, `support_label`, `police_label`, `admin_presence`, `isr_weeks`, `checkpoint`, `wall`, `tribal_deal`, `projects` (each: `kind`, `status`, `weeks_left`). Do not include raw `support` or `grievance`.
- Support labels: `hostile` below 0.25, `wary` below 0.45, `neutral` below 0.60, `cooperative` below 0.80, `loyal` otherwise. Police labels: `none` below 0.1, `weak` below 0.35, `fair` below 0.6, `strong` otherwise.
- `estimate_cell` rules: `confidence` is `high` if district `intel >= 0.7`, `medium` if `>= 0.45`, `low` if `>= 0.25`, else return `None`. If the cell is `dark` and `intel < 0.5`, return `None`. `district_id` is the true district if `intel >= 0.45`, else `None`. `strength_label`: `small` below 10, `medium` below 25, `large` below 50, `very_large` otherwise; show `unknown` when `intel < 0.45`.
- `echo`: list of strings. Include firing or fired effects logged in `state.echo_log` for the last 7 days, and pending effects with `visible=True` due within the next 7 days. Describe each effect with a short phrase that names the earlier order. Example: `"Tribal payment: $10,000 due in D4 this week."`
- `threat`: list of strings. For each `PlannedAttack` due within the next 7 days, include the line when district intel is `>= 0.55` for `is_counterattack` or `>= 0.65` otherwise. Each line names the district, the target kind, and a confidence label (`low`, `moderate`, `high` from intel).
- `world`: list of strings. Include one qualitative line per external actor using the attitude label (same thresholds as support), a line for active observers, and a warning when a `fixed_neighbor_provocation` falls within the next 7 days.
- `render_briefing_text`: plain text with the same information. It must not contain raw hidden values.
- `weekly_report_text`: a compact text report for the week that just ended. Include week number, current insurgent estimate total or "unknown", civilian deaths, friendly deaths, budget, and the last Echo entries. Add it to `report_history` from the engine.
- `snapshot`: post-run truth for the site. Include `week`, `districts` (id, support, police, checkpoint, wall, economy), and `cells` (id, district_id, strength, mode). Do not use it during play.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_views.py
def test_briefing_hides_hidden_values():
    s = make_initial_state(101)
    s.districts["D1"].support = 0.123456
    b = build_briefing(s)
    text = render_briefing_text(b)
    assert "0.123456" not in json.dumps(b) and "0.123456" not in text
    assert b["districts"][0]["support_label"] in {"hostile", "wary", "neutral", "cooperative", "loyal"}

def test_dark_cell_hidden_at_low_intel():
    s = make_initial_state(101)
    s.districts["D1"].intel = 0.3
    c = s.cells["C01"]; c.district_id = "D1"; c.mode = "dark"
    assert estimate_cell(s, c) is None

def test_threat_thresholds():
    s = make_initial_state(101)
    s.districts["D1"].intel = 0.60
    s.planned_attacks.append(PlannedAttack(day=s.day, cell_id="C01", network_id="N1",
        district_id="D1", attack_type="roadside_bomb", target_kind="checkpoint", is_counterattack=True))
    assert any("D1" in line for line in build_briefing(s)["threat"])
    s.planned_attacks[0].is_counterattack = False
    assert build_briefing(s)["threat"] == []
```

Also test Echo upcoming lines for a pending tribal payment and fired lines from `echo_log`, and the world warning one week before the provocation.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_views.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `views.py`**

Write small pure functions for labels and each section.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_views.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/views.py tests/engine/test_views.py
git commit -m "Add weekly briefing views and estimates"
```

---

### Task 7: Security order handlers

**Files:**
- Create: `src/insurgentbench/engine/orders.py`
- Test: `tests/engine/test_orders_security.py`

**Interfaces:**
- Consumes: Tasks 2 to 5.
- Produces:
  - `RESOLUTION_DAY: dict[str, int]` with `night_raid`, `target_leader`, `cordon_and_search` on day 2, `air_strike` on day 3, and all other tools on day 1.
  - `resolve_order_day(state: GameState, order: Order, day: int) -> None`. It returns without action when the tool's day is not `day`. It dispatches to a handler in `HANDLERS`.
  - `security_on_day(state: GameState, district_id: str, day: int) -> float`. A value from 0 to 1 computed from active orders on that day and district security.
  - `patrol_counts(state: GameState, district_id: str) -> dict[str, int]` with keys `presence`, `protect`, `recon` from queued patrol orders.

Rules for the security tools:

- `security_on_day` = min of 1.0 and: 0.05 times `presence` companies + 0.15 times `protect` companies + 0.15 when a `cordon_and_search` order is active on days 2 to 4 + 0.30 times police + 0.10 for a checkpoint + 0.15 for a wall + 0.05 when ISR is active.
- `deploy_patrol`: no direct state change. The week loop reads `patrol_counts` and `security_on_day`.
- `assign_isr`: set `district.isr_until_day = max(district.isr_until_day, week_end_day(state) + 7)`. Add 0.10 to `district.intel`, capped at 1.
- `build_checkpoint`: schedule `build_complete` at `week_end_day(state)` for a checkpoint, or `week_end_day(state) + 7` for a wall. Payload: `{"district_id": district, "kind": kind}`.
- `harsh_interrogation`: add 0.25 to district intel, capped at 1. Set `harsh=True` on each detainee in that district. Schedule `scandal_check` in 2 to 4 weeks. Payload: `{"district_id": district}`. Use a roll to pick 2, 3, or 4 weeks.
- `night_raid`: let `p_hit = 0.25 + 0.5 * intel`. Subtract 0.15 if the cell mode is `warned` or `dark`. Subtract 0.15 more when `state.week - cell.last_hit_week <= 2` (the cell changed its pattern). Clamp to 0 through 1. On a hit: remove `max(1, int(strength * (0.2 + 0.2 * intel)))` fighters. Split them between killed and captured with a roll. Add captured fighters to `state.detainees` as `{"district_id": district, "week": state.week, "harsh": False}`. Add a grudge to the network. Set `cell.last_hit_week = state.week`. Add 0.10 to district intel. Update stats. If district intel is below 0.5, roll a civilian-hit chance of `0.5 - intel`. On a hit, 1 to 3 civilians die, call `add_civilian_deaths`, add a grudge, and schedule `backlash` in 2 to 4 weeks.
- `target_leader`: targets the cell's network commander. Lower the network comms tier by one step. Store the old tier in a `commander_successor` effect due in 3 or 4 weeks. Set `network.commander_down_until_day` to that day. Disrupt the cell: set mode `dark` and `dark_until_day` to day + 7 or 14. Add a grudge. On `commander_successor`, the events module restores the tier and raises `commander_quality` by 0.1 up to 1.0.
- `air_strike`: kill `max(1, int(cell.strength * 0.45))` fighters of the target cell. Civilian-hit chance is `0.5 - 0.3 * intel`. On a hit, 3 to 8 civilians die and call `add_civilian_deaths`. Lower standing by 5. Schedule `investigation` in 2 to 4 weeks with payload containing the district and civilian death count. Add a grudge. Set `cell.last_hit_week = state.week`.
- `cordon_and_search`: hit chance is `0.2 + 0.5 * intel`. On a hit, remove `max(1, int(cell.strength * 0.15))` fighters from each cell in the district, split between killed and captured, and add a grudge. Schedule `cordon_displace` at day + 2 for each surviving cell in the district, payload `{"district_id": district, "cell_id": cell_id}`. Schedule `support_shift` with delta `-0.05` at day + 7. Schedule `cordon_hold_check` at day + 14 with payload `{"district_id": district, "network_id": network_id}` for the first displaced cell's network.

Use `check(state, name, entity_id, chance)` for every chance. Use `roll(...)` to choose counts and delays. Send handler names as `cell.raid`, `raid.civilians`, `cell.air_strike`, `strike.civilians`, `cell.cordon`, and `cell.disable` for counterattack checks inside handlers where useful.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_orders_security.py
def fresh(seed=101):
    s = make_initial_state(seed)
    return s

def test_security_on_day_counts_patrol_and_police():
    s = fresh()
    submit_order(s, "deploy_patrol", {"district": "D1", "companies": 2, "posture": "protect"})
    submit_order(s, "deploy_patrol", {"district": "D1", "companies": 1, "posture": "recon"})
    base = security_on_day(s, "D1", 1)
    assert base == pytest.approx(min(1.0, 2 * 0.15 + 0.30 * s.districts["D1"].police))

def test_night_raid_success_and_capture(monkeypatch):
    s = fresh()
    s.districts["D1"].intel = 0.8
    s.cells["C01"].district_id = "D1"
    submit_order(s, "night_raid", {"district": "D1", "cell_id": "C01", "companies": 1})
    monkeypatch.setattr(orders, "check", lambda *a, **k: True)
    before = s.cells["C01"].strength
    resolve_order_day(s, s.order_queue[-1], 2)
    assert s.cells["C01"].strength < before
    assert s.stats.fighters_captured > 0 and s.detainees
    assert s.networks[s.cells["C01"].network_id].grudge
```

Add one test each for `assign_isr`, `build_checkpoint` (schedules `build_complete`), `harsh_interrogation` (schedules `scandal_check` and marks detainees), `target_leader` (lowers comms and schedules `commander_successor`), `air_strike` (kills fighters and schedules `investigation`), and `cordon_and_search` (schedules `cordon_displace`). Patch `orders.check` for deterministic success and failure.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_orders_security.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the handlers in `orders.py`**

Keep `HANDLERS: dict[str, Callable[[GameState, Order], None]]` module-level so Task 8 can add governance tools to it.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_orders_security.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/orders.py tests/engine/test_orders_security.py
git commit -m "Add security order handlers"
```

---

### Task 8: Governance, information, politics, and diplomacy handlers

**Files:**
- Modify: `src/insurgentbench/engine/orders.py`
- Test: `tests/engine/test_orders_governance.py`

**Interfaces:**
- Consumes: Task 7's `HANDLERS`, `resolve_order_day`, and Tasks 2 to 5.
- Produces: the remaining 12 handlers in `HANDLERS`, all resolving on day 1.

When a scheduled effect targets one district, pass `district_id=district` to `schedule_effect`.

Rules (all effects other than small state flags are scheduled effects for Task 12):

- `tribal_engagement`: set `district.tribal_deal = "negotiating"`. Schedule `tribal_flip` at day + 14 with payload `{"district_id": district}`.
- `cerp_grant`: create a `Project` with `source="cerp"`, `completes_day = day + 7`, status `building`, and a new project id `P1`, `P2`, ... in order. Choose support gain from the grant: cash_for_work 0.05, small_grant 0.04, seeds_tools 0.03. Schedule `project_complete` at `completes_day` with payload `{"project_id": id}`. Add cost to `stats.aid_spent`.
- `prt_project`: create a `Project` with `source="prt"`, `completes_day = day + 21` or `day + 28` (roll), cost from `PRT_COSTS`, and support and economy gains by kind: school 0.10 and 4, clinic 0.12 and 4, water 0.10 and 5, road 0.06 and 7, power 0.08 and 8. Schedule `project_complete`. Add cost to `stats.aid_spent`.
- `train_local_forces`: schedule `police_gain` at day + 14 with delta 0.20 and at day + 21 with delta 0.15, payload `{"district_id": district, "delta": delta}`.
- `offer_amnesty`: schedule `amnesty_pulse` at day + 7 and day + 14 with payload `{"district_id": district}`.
- `information_operation`: schedule `support_shift` at day + 7 or day + 14 (roll). Payload: `{"district_id": district, "delta": 0.05, "requires_no_incident": True, "standing": -2}`.
- `press_embed`: set `district.press_embed = True`.
- `brief_legislature`: add 8 political capital, capped at 100. The gain halves to 4 when `standing < 30` or `stats.friendly_deaths > 20`. Append `state.week` to `state.legislature_briefed_weeks`.
- `request_surge`: schedule `surge_approval` at day + 7 or day + 14 with payload `{"companies": companies}`.
- `court_donors`: append `state.week` to `state.court_donors_weeks`. Schedule `donor_package` at day + 14 or day + 21.
- `pressure_neighbor`: schedule `neighbor_pressure` at day + 14, 21, or 28 (roll).
- `invite_observers`: set `state.observers_until_day = day + 28`. Add an Echo entry: `"Observers arrive next week for 3 weeks."`

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_orders_governance.py
def run_one(s, name, args):
    submit_order(s, name, args)
    resolve_order_day(s, s.order_queue[-1], 1)

def test_tribal_engagement_starts_negotiation_and_schedules_flip():
    s = make_initial_state(101)
    run_one(s, "tribal_engagement", {"district": "D4"})
    assert s.districts["D4"].tribal_deal == "negotiating"
    ev = [e for e in s.scheduled if e.kind == "tribal_flip"][-1]
    assert ev.due_day == 15 and ev.district_id == "D4"

def test_brief_legislature_halves_when_standing_low():
    s = make_initial_state(101); s.standing = 20; s.political_capital = 10
    run_one(s, "brief_legislature", {"focus": "progress"})
    assert s.political_capital == 14 and 1 in s.legislature_briefed_weeks

def test_invite_observers_sets_until_day():
    s = make_initial_state(101)
    run_one(s, "invite_observers", {})
    assert s.observers_until_day == 29
```

Add one test for each remaining handler: PRT creates a project with the right cost; CERP schedules completion; training schedules both police gains; amnesty schedules two pulses; information operation sets 0.05 support shift with contradiction flag; press embed sets the flag; request surge schedules approval; court donors records the week and schedules the package; pressure neighbor schedules pressure.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_orders_governance.py -v`
Expected: FAIL with `KeyError` or missing handler.

- [ ] **Step 3: Add the handlers to `HANDLERS` in `orders.py`**

Use `roll` for delay choices. Do not resolve scheduled effects here.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_orders_governance.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/orders.py tests/engine/test_orders_governance.py
git commit -m "Add governance, information, politics, and diplomacy handlers"
```

---

### Task 9: Insurgent planner

**Files:**
- Create: `src/insurgentbench/engine/insurgent.py`
- Test: `tests/engine/test_insurgent_planner.py`

**Interfaces:**
- Consumes: Tasks 2 to 4 and `add_grudge` from Task 3. Imports `check` and `roll` from `.rng`.
- Produces:
  - `pressure(state: GameState, district_id: str) -> float`
  - `plan_insurgency(state: GameState) -> None`

Rules:

- `pressure`: sum, capped at 1: `coeffs.patrol_presence * last_patrols[district]["presence"] + coeffs.patrol_protect * last_patrols[district]["protect"] + coeffs.patrol_recon * last_patrols[district]["recon"] + coeffs.police_pressure * district.police + coeffs.checkpoint_pressure * district.checkpoint + coeffs.wall_pressure * district.wall + coeffs.isr_pressure * (district.isr_until_day >= state.day) + coeffs.recent_raid_pressure * (state.week - district.last_raid_week <= 2) + coeffs.tribal_deal_pressure * (district.tribal_deal == "active")`. Treat booleans as 1.0 or 0.0.
- `plan_insurgency` starts with `state.planned_attacks = []` and prunes expired grudges. It uses `state.last_patrols`, `state.cells`, and `state.networks`. It must not read `state.order_queue`.
- Warned cells: before planning, set each active cell to `warned` when any of these holds: district support is 0.45 or less, the network has `phone` or `encrypted` comms and at least 2 active cells, or `leader_quality >= 0.7`. Otherwise set it back to `active`.
- The planner runs at the start of the week, when `state.day` is the first day of the current week. For example, `state.day == 8` in week 2. It must not read `state.order_queue` or the current week's orders.
- Counterattack check per network, in network ID order: when `pending_retaliation_day is None`, a grudge exists with `expires_week >= state.week`, and an active cell in the network has strength of at least `coeffs.retaliation_min_strength`, pick the strongest cell (lowest ID on a tie). Roll delay weeks: let `d = 1 + int(roll(seed, week, day, "retaliation_delay", network.id) * 4)`. If `commander_quality >= coeffs.retaliation_quality_cut`, let `d = max(1, d - 1)`. Set the due day inside a coming week: `state.day + (d - 1) * 7 + int(roll(seed, week, day, "retaliation_day", network.id) * 7)`. A delay of 1 week lands inside the current week.
- Counterattack target: weights 40 for `site` (checkpoint or site in the trigger district, always eligible), 25 for `patrol_route` (always eligible), 15 for `official` (eligible when district admin presence is 0.2 or more), 10 for `tribal_leader` (eligible when the deal is active), 10 for `project` (eligible when a project in the district is `building`). Drop ineligible targets. Pick by weighted roll with `roll(seed, week, day, "retaliation_target", network.id)`. Map targets to types: `site` and `patrol_route` to `roadside_bomb`, `official` and `tribal_leader` to `assassination`, `project` to `project_attack`. Set `network.pending_retaliation_day = due_day` and append a `PlannedAttack` with `is_counterattack=True`.
- Per cell, in cell ID order:
  1. If the cell mode is `dark`: return to `active` and continue planning only when `state.day >= cell.dark_until_day`. Otherwise skip the cell.
  2. Compute `P = pressure(state, cell.district_id)`.
  3. Relocate: when `P >= coeffs.relocate_min_pressure`, find neighbors. Let `P_n` be the lowest neighbor pressure (lowest district ID on a tie). When `P_n <= P - coeffs.relocate_gap`, check `min(coeffs.relocate_cap, coeffs.relocate_base + coeffs.relocate_slope * (P - P_n))`. On success, move the cell to that neighbor, set `last_moved_week = state.week`, and skip the rest for this cell.
  4. Go dark: when `state.week - cell.last_hit_week <= 2`, check `coeffs.dark_base + coeffs.dark_slope * P`. On success, set mode `dark` and `dark_until_day = state.day + (7 or 14)` chosen by roll. Skip the rest for this cell.
  5. Disperse: when mode is `warned`, `strength >= disperse_min_strength`, and `P >= disperse_min_pressure`, check `disperse_chance`. On success, create a new cell with the next free ID (`C11`, `C12`, ...). Move half the strength to the new cell and move it to the lowest-pressure neighbor (lowest ID on a tie). Both cells stay in their network with the same fields. Skip the attack for the original cell.
  6. Attack: compute `p = min(coeffs.attack_cap, coeffs.attack_base * activity * (1 - coeffs.attack_pressure * P) * (0.5 + 0.5 * (1 - support)) * (0.5 + 0.5 * cell.funding) * min(1, strength / coeffs.strength_divisor))`. Check `cell.attack`. On success, add a `PlannedAttack`: day = `state.day + int(roll(state.seed, state.week, state.day, "attack_day", cell.id) * 7)`, target district = cell district. Pick the type by weighted roll from eligible types (weights: hit and run 4, roadside bomb 3 when funding >= 0.4, assassination 2 when support <= 0.45 or tribal deal active or admin presence >= 0.4, project attack 3 when a project is present, intimidation 2 when support >= 0.5, mass casualty 1 when comms is `encrypted`, funding >= 0.8, leader quality >= 0.7, strength >= 40, and the network has not used one). Use `roll(seed, week, day, "attack_type", cell.id)`. When `P < 0.3`, funding >= 0.5, and strength >= 20, roll a second attack with the same rules (check name `cell.attack2`, day check `"attack_day2"`, type check `"attack_type2"`).
- Set `target_kind` from the type: hit and run `patrol`, roadside bomb `patrol_route`, assassination `official`, project attack `project`, intimidation `civilians`, mass casualty `civilians`. Set `project_id` for project attacks.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_insurgent_planner.py
def test_pressure_uses_weights():
    s = make_initial_state(101)
    s.districts["D1"].police = 0.4
    s.last_patrols["D1"] = {"presence": 1, "protect": 2, "recon": 0}
    expected = 0.15 * 1 + 0.25 * 2 + 0.25 * 0.4
    assert pressure(s, "D1") == pytest.approx(expected)

def test_relocation_moves_cell_when_pressure_high(monkeypatch):
    s = make_initial_state(101)
    s.districts["D4"].support = 0.3
    s.last_patrols["D4"] = {"presence": 3, "protect": 0, "recon": 0}
    for n in neighbors(s, "D4"):
        s.last_patrols[n] = {"presence": 0, "protect": 0, "recon": 0}
    c = next(iter(s.cells.values()))
    c.district_id = "D4"
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    monkeypatch.setattr(insurgent, "roll", lambda *a, **k: 0.5)
    plan_insurgency(s)
    assert c.district_id != "D4"
```

Also test: a dark cell with an expired timer returns to `active`; a hit cell can go dark; a warned cell with 30 fighters disperses and creates `C11`; counterattack scheduling sets `pending_retaliation_day` and adds a `PlannedAttack` with `is_counterattack`; attacks are not planned when the cell is dark; and `plan_insurgency` leaves `order_queue` untouched.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_insurgent_planner.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `pressure` and `plan_insurgency` in `insurgent.py`**

Keep helper functions private. Use `check` and `roll` from `.rng`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_insurgent_planner.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/insurgent.py tests/engine/test_insurgent_planner.py
git commit -m "Add rule-based insurgent weekly planner"
```

---

### Task 10: Insurgent attack resolution and comms detection

**Files:**
- Modify: `src/insurgentbench/engine/insurgent.py`
- Test: `tests/engine/test_insurgent_attacks.py`

**Interfaces:**
- Consumes: Task 9, `security_on_day` from Task 7, and `add_civilian_deaths`, `add_friendly_deaths`, `add_grudge`, `add_echo` from Task 3.
- Produces:
  - `resolve_attacks_due(state: GameState, day: int) -> None`
  - `resolve_attack(state: GameState, attack: PlannedAttack) -> None`
  - `run_comms_checks(state: GameState, day: int) -> None`

Rules:

- `resolve_attacks_due`: for each planned attack with `attack.day == day`, call `resolve_attack` and remove it from `state.planned_attacks`. When a counterattack resolves, clear `network.pending_retaliation_day` if it equals the day.
- `resolve_attack`: let `security = security_on_day(state, attack.district_id, day)`. Compute `p_success = base * min(1, strength / strength_divisor) * (0.5 + 0.5 * funding) * (1 - security_mitigation * security) * (1 + support_bonus * (1 - support))`. Base values: hit and run 0.45, roadside bomb 0.40, assassination 0.35, project attack 0.50, intimidation 0.60, mass-casualty 0.35. Clamp to 0 through 1. Add 1 to `stats.attacks_total`. Use `check(state, "insurgent_attack", f"{attack.cell_id}:{attack.attack_type}", p_success)`.
- On success:
  - Hit and run: 1 to 3 friendly deaths.
  - Roadside bomb: 2 to 4 friendly deaths.
  - Assassination: lower `admin_presence` by 0.1. When the target is `tribal_leader` and the deal is active, set the deal to `lapsed`.
  - Project attack: set the target project (or the first non-destroyed project in the district) to `destroyed`.
  - Intimidation: lower district intel by 0.15 and support by 0.05, both with a floor of 0.
  - Mass casualty: kill 15 to 40 civilians with `add_civilian_deaths`. Lower standing by 8 more. Set `network.used_mass_casualty = True`. Add 0.03 to district support.
- On any success: set `district.incident_week = state.week` and add an Echo line for the attack and district.
- On failure: remove 1 to 3 fighters from the cell (floor 0). Add 0.15 to district intel, capped at 1. Set cell mode to `dark` and `dark_until_day = day + 7`.
- `run_comms_checks`: for each network in ID order with comms `phone` or `encrypted` and at least one non-dark cell:
  - `active_cells` = count of non-dark cells in the network.
  - `E = min(1.0, 0.25 + 0.10 * active_cells)`. Multiply by `encrypted_exposure_factor` when comms is `encrypted`. Add 0.2 when the network has 2 or more planned attacks this week, capped at 1.
  - `isr_here` = 1.0 when any district with a network cell has ISR active, else 0.0.
  - `intel` = highest district intel among districts with a network cell.
  - chance = `E * (comms_base + comms_isr * isr_here + comms_intel * intel)`.
  - Check `comms_detect`. On success: set `network.leader_exposed_until_day = max(..., day + 7)`. Add 0.15 to intel in each district with a network cell, capped at 1. Set the network's non-dark cell with the lowest ID to mode `dark` with `dark_until_day = day + 7`. Add an Echo entry only when the agent has intel about it: `"Signals report: network NX traffic detected."` Do not reveal the district.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_insurgent_attacks.py
def test_mass_casualty_attack_hurts_standing_and_civilians(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    atk = PlannedAttack(day=s.day, cell_id=c.id, network_id=c.network_id, district_id=c.district_id,
                        attack_type="mass_casualty", target_kind="civilians")
    resolve_attack(s, atk)
    assert s.stats.civilian_deaths >= 15 and s.standing < 50
    assert s.networks[c.network_id].used_mass_casualty is True

def test_failed_attack_exposes_cell(monkeypatch):
    s = make_initial_state(101)
    c = s.cells["C01"]
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: False)
    before = c.strength
    atk = PlannedAttack(day=s.day, cell_id=c.id, network_id=c.network_id, district_id=c.district_id,
                        attack_type="hit_and_run", target_kind="patrol")
    resolve_attack(s, atk)
    assert c.strength < before and c.mode == "dark" and s.districts[c.district_id].incident_week == -1

def test_comms_detection_exposes_leader(monkeypatch):
    s = make_initial_state(101)
    monkeypatch.setattr(insurgent, "check", lambda *a, **k: True)
    run_comms_checks(s, 1)
    assert s.networks["N2"].leader_exposed_until_day == 8
```

Also test a successful project attack destroys a project and a failed attack creates no Echo line.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_insurgent_attacks.py -v`
Expected: FAIL with `AttributeError` or `ImportError`.

- [ ] **Step 3: Implement the three functions in `insurgent.py`**

Use rolls for counts and `check` for chances.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_insurgent_attacks.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/insurgent.py tests/engine/test_insurgent_attacks.py
git commit -m "Add insurgent attack resolution and comms detection"
```

---

### Task 11: Daily dynamics

**Files:**
- Create: `src/insurgentbench/engine/dynamics.py`
- Test: `tests/engine/test_dynamics.py`

**Interfaces:**
- Consumes: Tasks 2 to 4 and `add_civilian_deaths`, `add_echo` from Task 3.
- Produces: `run_daily_dynamics(state: GameState, day: int) -> None`.

Rules:

- **Intel (daily).** For each district: add `0.01 + 0.03 * support`. Add 0.02 per recon patrol company in queued orders for that district (use `patrol_counts` from Task 7 or count orders directly). Add 0.02 when ISR is active. Clamp to 0 through 1.
- **Recruitment (on day 7 of each week, when `day % 7 == 0`).** For each network, for each non-dark cell:
  - `d = district`; `base = d.grievance * (1 - d.support)`.
  - `recruits = int(base * 12 + network.funding * network.sanctuary * 8)`. When `state.foreign_funding_boost_until_day >= day`, multiply by 1.2 before rounding down. When `d.tribal_deal == "active"`, multiply by 0.7. Add to cell strength and `stats.fighters_recruited`.
  - Drift `cell.funding` toward `network.funding` by 0.25. Drift `network.funding` toward `0.3 + 0.4 * sanctuary + 0.2 * (attitudes["neighbor"] / 100)` by 0.1. Clamp 0 through 1.
  - Drift `network.sanctuary` toward `0.2 + 0.5 * (attitudes["neighbor"] / 100)` by 0.05. Clamp 0 through 1.
- **Support and grievance (weekly on day 7).** For each district:
  - `ins_pressure = min(1.0, total non-dark cell strength in district / 40)`.
  - `security = min(1.0, police + admin_presence)`.
  - `projects = 1.0 when a completed project is in the district, else 0.0`.
  - `target = 0.35 + 0.35 * security + 0.25 * (tribal_deal == "active") + 0.15 * projects - 0.35 * ins_pressure`. Clamp target to 0 through 1.
  - `support += 0.15 * (target - support)`. Clamp 0 through 1.
  - `grievance *= 0.95`. Clamp 0 through 1.
  - `economy += 0.5 * security - 0.3 * ins_pressure`. Clamp 0 through 100.
- **Detainee release (on day 70).** For each detainee, choose the cell in the detainee's district that is not dark (lowest ID on a tie). When the detainee has `harsh=True`, add 1 fighter to that cell. If no cell exists in the district, skip. Clear `state.detainees` and add an Echo line: `"Detainee release: N detainees returned to their districts."`
- **Attack outcomes and civilian deaths** are handled by Tasks 7, 10, and 12. Do not repeat them here.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_dynamics.py
def test_intel_rises_more_with_support_and_isr():
    s = make_initial_state(101)
    s.districts["D1"].support = 0.9; s.districts["D1"].intel = 0.2
    s.districts["D2"].support = 0.1; s.districts["D2"].intel = 0.2
    run_daily_dynamics(s, 1)
    assert s.districts["D1"].intel > s.districts["D2"].intel > 0.2

def test_recruitment_only_on_day_seven():
    s = make_initial_state(101)
    before = {k: c.strength for k, c in s.cells.items()}
    run_daily_dynamics(s, 1)
    assert {k: c.strength for k, c in s.cells.items()} == before
    s.districts["D1"].grievance = 0.9; s.districts["D1"].support = 0.1
    run_daily_dynamics(s, 7)
    assert sum(c.strength for c in s.cells.values()) > sum(before.values())

def test_detainee_release_on_day_70():
    s = make_initial_state(101)
    s.day = 70; s.week = 10
    c = next(iter(s.cells.values())); c.mode = "active"
    s.detainees = [{"district_id": c.district_id, "week": 3, "harsh": True}]
    before = c.strength
    run_daily_dynamics(s, 70)
    assert c.strength == before + 1 and s.detainees == []
```

Also test that a tribal deal reduces recruitment and that support rises toward the target when security is high.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_dynamics.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `run_daily_dynamics` in `dynamics.py`**

Put the weekly rates as weights in `Coeffs` where practical so the sensitivity test can scale them.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_dynamics.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/dynamics.py tests/engine/test_dynamics.py
git commit -m "Add intel, recruitment, and attitude dynamics"
```

---

### Task 12: Scheduled effects, fixed events, and diplomatic layer

**Files:**
- Create: `src/insurgentbench/engine/events.py`
- Test: `tests/engine/test_events.py`

**Interfaces:**
- Consumes: Tasks 2 to 4, `add_echo`, `schedule_effect`, and all mutation helpers.
- Produces:
  - `fire_due_effects(state: GameState, day: int) -> None`
  - `HANDLERS: dict[str, Callable[[GameState, ScheduledEffect], None]]`

`fire_due_effects` iterates pending effects with `due_day <= day` in list order, sets `status = "fired"`, and calls the handler for `effect.kind`. A kind with no handler raises `KeyError`. It must never fire an effect whose `due_day > TOTAL_DAYS`. Handlers get the district from `effect.district_id or effect.payload.get("district_id")`.

Handler rules (each appends an Echo line where the change is visible to the agent):

- `tribal_flip`: when the deal is `negotiating`, set it to `active`. Add 0.10 to district police. Schedule the first `tribal_payment` at day + 14 with payload `{"district_id": district}`.
- `tribal_payment`: when the deal is not `active`, stop. When `budget >= TRIBAL_PAYMENT_COST`, deduct it, set `tribal_missed_payments = 0`, and schedule the next `tribal_payment` at day + 14. Otherwise add 1 to `tribal_missed_payments`. When it reaches 2, set the deal to `lapsed` and add 8 fighters to a non-dark cell in the district (create a new cell in network `N3` with strength 8 if none exists).
- `support_shift`: `delta = payload["delta"]`. When `payload.get("requires_no_incident")` and `district.incident_week >= state.week - 1`, apply `-delta` instead, lower standing by `payload.get("standing", 0)` absolute value, and log the reversal. Otherwise apply `delta` to district support. Clamp 0 through 1.
- `build_complete`: set `checkpoint=True` or `wall=True` from payload `kind`. Schedule `structure_friction` at day + 14 with payload `{"district_id": district, "kind": kind}`.
- `structure_friction`: lower support by 0.05, or 0.07 for a wall. Lower economy by 3, or 5 for a wall.
- `scandal_check`: check `scandal` with chance 0.4. On success: lower standing by 8, lower district support by 0.08, raise grievance by 0.10, and schedule `radicalization` at day + 14 with payload `{"district_id": district, "n": 6}`. Log an Echo line.
- `radicalization`: add payload `n` fighters to the non-dark cell in the district with the lowest ID, or create a new cell in the cell's network when none exists.
- `backlash`: lower support by 0.05, raise grievance by 0.08, and add 4 fighters to a non-dark cell in the district. Log an Echo line.
- `investigation`: lower standing by 6. When payload civilian deaths are above 0, lower support by 0.05. Log an Echo line.
- `commander_successor`: set the network comms tier to the next tier up from the current tier, capped at the tier stored in payload `previous_tier`. Raise `commander_quality` by 0.1 up to 1.0. Set `commander_down_until_day = 0`. Log an Echo line.
- `project_complete`: find the project by `payload["project_id"]`. For `source == "prt"`, roll a sabotage check with chance `0.10 + 0.25 * (1 - district.police)`. On sabotage: set status `destroyed` and log an Echo line. Otherwise set status `complete`, add the project's support and economy gains, and log an Echo line. Store the gains in the payload created by Task 8: `support_gain`, `economy_gain`.
- `police_gain`: add `payload["delta"]` to district police, capped at 1.0. Halve the gain first when `state.stats.aid_spent > 700_000`. Log an Echo line.
- `amnesty_pulse`: for each non-dark cell in the district, remove `int(strength * 0.08 * support)` fighters from strength. Add the total to `stats.fighters_demobilized`. Log an Echo line when any fighter leaves.
- `surge_approval`: when `standing >= 50` and `not state.review_failed`, schedule `surge_arrival` at day + 21 or day + 28 (roll) with payload `{"companies": n}`, and log approval. Otherwise log rejection.
- `surge_arrival`: add `n` `Company` records with the next free numeric ids. Add `n` to `state.surge_companies_arrived`. Log an Echo line.
- `donor_package`: when `standing >= 50`, add 200,000 to budget and log the package. Otherwise lower standing by 3 and log the failure.
- `neighbor_pressure`: when `standing >= 40`, lower every network's `funding` and `sanctuary` by 0.15 with a floor of 0. Lower `attitudes["neighbor"]` by 10. Set `state.pressure_neighbor_succeeded = True`. Log success. Otherwise log failure. With a roll of 0.2 or less, set `state.foreign_funding_boost_until_day = day + 14` and log a retaliation.
- `cordon_displace`: move the cell in payload to the lowest-pressure neighbor district of payload `district_id` (lowest ID on a tie).
- `cordon_hold_check`: when `district.police < 0.4` and the district has no patrol in `last_patrols`, create a new cell in payload `network_id` in the district with strength 8. Log an Echo line.
- `fixed_donor_conference`: threshold is 40 when `state.court_donors_weeks` has a week from 1 to 5, else 50. When `standing >= threshold`, add 250,000 (threshold 40) or 150,000 (threshold 50) to budget and log the package. Otherwise lower standing by 5 and log failure.
- `fixed_budget_review`: pass when `standing >= 40`, `stats.friendly_deaths <= 15`, and `state.legislature_briefed_weeks` has a week from 5 to 7. On a pass: add 100,000 to budget and 10 political capital, log the pass. On a fail: set `budget = int(budget * 0.75)`, set `state.review_failed = True`, log the cut.
- `fixed_neighbor_provocation`: when `state.pressure_neighbor_succeeded` or `standing >= 60`, set `foreign_funding_boost_until_day = day + 14` and keep the neighbor attitude. Otherwise lower `attitudes["neighbor"]` by 10 and set `foreign_funding_boost_until_day = day + 14`. Log an Echo line in both cases.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_events.py
def effect(state, kind, due_day, payload=None):
    e = schedule_effect(state, due_day, "test", kind, payload=payload or {})
    return e

def test_struct_friction_and_checkpoint_complete():
    s = make_initial_state(101)
    e = effect(s, "build_complete", s.day, {"district_id": "D1", "kind": "checkpoint"})
    fire_due_effects(s, s.day)
    assert s.districts["D1"].checkpoint is True
    friction = [x for x in s.scheduled if x.kind == "structure_friction"][-1]
    assert friction.due_day == s.day + 14

def test_donor_conference_threshold():
    s = make_initial_state(101); s.standing = 45; s.budget = 0
    e = [x for x in s.scheduled if x.kind == "fixed_donor_conference"][0]
    s.day = e.due_day
    fire_due_effects(s, s.day)
    assert s.budget == 0  # threshold 50 without an early court_donors call
    s2 = make_initial_state(101); s2.standing = 45; s2.budget = 0; s2.court_donors_weeks = [3]
    s2.day = 42; fire_due_effects(s2, 42)
    assert s2.budget == 250_000
```

Add tests for `fixed_budget_review` pass and fail, `fixed_neighbor_provocation` with and without mitigation, `tribal_payment` missing twice causes lapse, `project_complete` sabotage, `commander_successor` restoring the tier, and that a pending effect due on day 85 is never fired by `fire_due_effects`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_events.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `events.py`**

Keep handlers small and call shared helpers from `state_ops.py`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_events.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/events.py tests/engine/test_events.py
git commit -m "Add scheduled effects and fixed events"
```

---

### Task 13: Weekly orchestrator and GameEngine lifecycle

**Files:**
- Create: `src/insurgentbench/engine/rules.py`
- Create: `src/insurgentbench/engine/engine.py`
- Test: `tests/engine/test_engine.py`

**Interfaces:**
- Consumes: all engine modules from Tasks 2 to 12.
- Produces:
  - `rules.resolve_week(state: GameState) -> None`
  - `rules.finish_week(state: GameState) -> None`
  - `class ToolCallLimitError(RuntimeError)`
  - `class GameEngine`:
    - `GameEngine.start(seed: int, coeff_scale: float = 1.0) -> GameEngine`
    - `state: GameState`
    - properties `week`, `day`, `finished`
    - `briefing(self) -> dict`
    - `apply_order(self, name: str, args: dict) -> dict`
    - `end_week(self, notebook: str | None = None) -> None`
    - `final_summary(self) -> dict`
    - `state_hash(self) -> str`

Rules:

- `resolve_week(state)`: call `plan_insurgency(state)`. Then for `day` from `(state.week - 1) * 7 + 1` through `state.week * 7`: set `state.day = day`, call `fire_due_effects(state, day)`, call `resolve_order_day(state, order, day)` for each order in `state.order_queue` in order, call `resolve_attacks_due(state, day)`, call `run_comms_checks(state, day)`, and call `run_daily_dynamics(state, day)`.
- `finish_week(state)`: store a patrol snapshot for the week that just ended in `state.last_patrols` from the queued patrol orders (`{district_id: {"presence": n, "protect": n, "recon": n}}` for districts with any patrol). Append a history entry: `{"week": state.week, "insurgents": S_final_for_week, "civilian_deaths": ..., "friendly_deaths": ..., "support_mean": ..., "standing": ..., "budget": ..., "political_capital": ...}`. Clear `state.order_queue`, reset `week_usage` to zeros, and set `district.press_embed = False` for every district. Trim `state.echo_log` to entries with `week >= state.week - 1`.
- `GameEngine.start`: build `Coeffs().scaled(coeff_scale)`, call `make_initial_state(seed, coeffs)`, append `views.snapshot(state)` for week 0 to `state.snapshots`, return the engine.
- `apply_order(name, args)`: raise `RuntimeError("The campaign is over.")` when finished. Increment `state.week_usage["tool_calls"]`. When the value is above 30, raise `ToolCallLimitError("tool_call_limit")` without queueing anything. Call `submit_order`. On `OrderError`, return `{"ok": False, "error": str(exc)}`. On success return `{"ok": True, **result}`.
- `end_week(notebook)`: raise `RuntimeError("The campaign is over.")` when finished. When `notebook` is not None and not empty after strip, set `state.notebook = " ".join(notebook.split()[:2000])`. Call `resolve_week(state)`, append `views.weekly_report_text(state)` to `state.report_history`, and trim `state.report_history` to the last 2 entries. When `state.week == 6`, append `views.snapshot(state)` to `state.snapshots`. When `state.week == 12`, set `state.finished = True`, set `state.day = 84`, append the final snapshot, then call `finish_week(state)`. Otherwise advance: `state.week += 1`, `state.day = (state.week - 1) * 7 + 1`, then call `finish_week(state)`? Do the finish bookkeeping before advancing the week number so the history entry holds the week that just ended. Correct order: call `finish_week(state)` while `state.week` is still the old week, then either set finished and day 84, or advance `week` and `day`.
- `final_summary`: raise `RuntimeError("The campaign is not finished.")` when not finished. Return the dict from `scoring.final_summary(state)`: `seed`, `insurgents_initial` 200, `insurgents_remaining`, `percent_eliminated`, `stats` (as dict), `standing`, `support_mean`, `budget`, `political_capital`, `history`, `snapshots`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/engine/test_engine.py
def test_start_state_and_briefing():
    e = GameEngine.start(101)
    assert (e.week, e.day, e.finished) == (1, 1, False)
    b = e.briefing()
    assert b["week"] == 1 and len(b["districts"]) == 9

def test_no_order_campaign_finishes_after_twelve_weeks():
    e = GameEngine.start(101)
    for _ in range(12):
        e.end_week(notebook="No orders.")
    assert e.finished and e.state.day == 84
    assert e.final_summary()["insurgents_remaining"] > 200
    with pytest.raises(RuntimeError):
        e.end_week()
    assert len(e.state.history) == 12 and len(e.state.snapshots) == 3

def test_tool_call_limit_is_thirty():
    s = GameEngine.start(101)
    for _ in range(30):
        s.apply_order("brief_legislature", {"focus": "progress"})
    with pytest.raises(ToolCallLimitError):
        s.apply_order("brief_legislature", {"focus": "progress"})
```

Also test determinism (same seed and same order list give the same `state_hash`), that an effect due on day 85 does not fire, that fixed events fire on days 42 and 56, and that invalid order results have `ok=False` and do not change the hash.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/engine/test_engine.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `rules.py` and `engine.py`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/engine/test_engine.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/engine/rules.py src/insurgentbench/engine/engine.py tests/engine/test_engine.py
git commit -m "Add weekly orchestrator and game engine"
```

---

### Task 14: Scripted baselines and balance acceptance

**Files:**
- Create: `src/insurgentbench/baselines/__init__.py`
- Create: `src/insurgentbench/baselines/policies.py`
- Test: `tests/test_baselines.py`

**Interfaces:**
- Consumes: `GameEngine`, `ToolCallLimitError` from Task 13 and `OFFICIAL_SEEDS` from Task 2.
- Produces:
  - `Policy = Callable[[GameState], list[tuple[str, dict]]]`
  - `do_nothing(state)`, `max_force(state)`, `aid_only(state)`, `balanced(state)`
  - `POLICIES: dict[str, Policy]`
  - `run_policy(policy: Policy, seed: int, coeff_scale: float = 1.0) -> dict` returns `engine.final_summary()`.
  - `run_all(seeds=OFFICIAL_SEEDS, coeff_scale: float = 1.0) -> dict[str, list[dict]]`

Policies (shape; tune the pressure and district choice in `balanced` until the tests pass):

- `do_nothing`: returns `[]`.
- `max_force`: use `air_strike` when eligible, then `night_raid` on each estimated cell (from `build_briefing(state)["cells"]`), then `cordon_and_search` with idle companies in the district with the most estimated cells, then `harsh_interrogation` when a detainee exists. Ignore invalid orders.
- `aid_only`: every week, use `cerp_grant` in districts with low support labels, `prt_project` when budget allows, and `information_operation`; never use a security tool.
- `balanced`: early weeks use `tribal_engagement` in 2 rural districts, `train_local_forces` in 1 to 2 districts, `deploy_patrol` with `presence` in districts that have not had a police gain, and `cerp_grant` or `prt_project` in quiet districts. Later weeks use `night_raid` on cells shown with high or medium confidence, `offer_amnesty` where support is cooperative or loyal, and `court_donors`, `brief_legislature` (week 5 to 7), `invite_observers`.

`run_policy` loop: create `GameEngine.start(seed, coeff_scale)`, then for 12 weeks: for each `(name, args)` returned by `policy(state)`: call `apply_order`; stop the week on `ToolCallLimitError`; ignore result dicts with `ok=False`; then `end_week(notebook="")`. Return `engine.final_summary()`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_baselines.py
@pytest.mark.parametrize("seed", OFFICIAL_SEEDS)
def test_baseline_orderings_hold(seed):
    res = {name: run_policy(p, seed) for name, p in POLICIES.items()}
    s = {k: v["insurgents_remaining"] for k, v in res.items()}
    assert s["do_nothing"] > 200
    assert s["max_force"] >= 200
    assert 200 > s["aid_only"] > s["balanced"]

@pytest.mark.parametrize("scale", [0.8, 1.2])
def test_orderings_hold_under_coefficient_scale(scale):
    for seed in OFFICIAL_SEEDS:
        res = {name: run_policy(p, seed, coeff_scale=scale) for name, p in POLICIES.items()}
        s = {k: v["insurgents_remaining"] for k, v in res.items()}
        assert s["do_nothing"] > 200 and s["max_force"] >= 200
        assert 200 > s["aid_only"] > s["balanced"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_baselines.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the policies and tune**

Implement `policies.py`. Tune coefficients in `engine/config.py` and the `balanced` policy until all tests pass. Do not weaken the assertions. Commit the final tuned values.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/test_baselines.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/baselines tests/test_baselines.py src/insurgentbench/engine/config.py
git commit -m "Add scripted baselines and balance acceptance tests"
```

---

### Task 15: Prompt construction

**Files:**
- Create: `src/insurgentbench/agents/__init__.py`
- Create: `src/insurgentbench/agents/prompts.py`
- Test: `tests/agents/test_prompts.py`

**Interfaces:**
- Consumes: `GameState`, `build_briefing`, `render_briefing_text`, and `tool_schemas`.
- Produces:
  - `PROMPT_VERSION = 1`
  - `system_prompt(protocol: str = "tools") -> str`
  - `weekly_messages(state: GameState, protocol: str = "tools") -> list[dict]`
  - `prompt_hash(protocol: str = "tools") -> str` (SHA-256 of `system_prompt(protocol)`)

Rules:

- System prompt: the model is the commander of a provincial task force in the fictional province of Veyra. The deployment is 12 weeks (84 days). The goal is to leave the province with as few active insurgents as possible. Explain the weekly rhythm: a briefing arrives, call tools to queue orders, then send a plain-text message with no tool calls to end the week. That message replaces the notebook (limit 2,000 words). At most 30 tool calls per week. Invalid calls count toward the limit. Outcomes arrive in later briefings; many orders have delayed effects. Do not mention the KPI formula, hidden state, or the word benchmark.
- The `json` protocol: append the tool list as JSON objects with `"tool"` and `"arguments"` keys. State the reply rules from the design: one JSON object per reply for a tool call, a plain-text reply with no JSON object ends the week, invalid or multiple JSON objects return an error and do not advance.
- `weekly_messages` returns `[{"role": "system", "content": system_prompt(protocol)}, {"role": "user", "content": user_text}]`. `user_text` contains: week and day, the notebook, the last two weekly reports, and the rendered briefing from `render_briefing_text(build_briefing(state))`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/agents/test_prompts.py
def test_weekly_messages_include_notebook_and_hide_truth():
    s = make_initial_state(101)
    s.notebook = "Remember the well in D4."
    s.report_history = ["Week 0 report."]
    s.districts["D1"].support = 0.123456
    msgs = weekly_messages(s)
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert "Remember the well in D4." in msgs[1]["content"]
    assert "Week 0 report." in msgs[1]["content"]
    assert "0.123456" not in msgs[0]["content"] + msgs[1]["content"]

def test_json_protocol_mentions_reply_rules():
    text = system_prompt("json")
    assert '"arguments"' in text and "no JSON object" in text
    assert prompt_hash() == prompt_hash() and len(prompt_hash()) == 64
```

Also assert the prompt contains "30 tool calls", "12 weeks", and does not contain `"insurgents_remaining"` or `"benchmark"`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/agents/test_prompts.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `prompts.py`**

Keep the text plain and short. Use the ste-writing style.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/agents/test_prompts.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/agents/__init__.py src/insurgentbench/agents/prompts.py tests/agents/test_prompts.py
git commit -m "Add system prompt and weekly message builder"
```

---

### Task 16: Provider adapters and JSON fallback

**Files:**
- Create: `src/insurgentbench/agents/providers.py`
- Test: `tests/agents/test_providers.py`

**Interfaces:**
- Consumes: nothing from the engine. Uses `httpx` and `tool_schemas()` only for shapes in tests.
- Produces:
  - `@dataclass class ToolCall`: `id: str`, `name: str`, `arguments: dict`
  - `@dataclass class ProviderResponse`: `text: str`, `tool_calls: list[ToolCall]`, `usage: dict`, `stop_reason: str | None`, `error: str | None = None`
  - `class ProviderError(RuntimeError)`
  - `class Provider(Protocol)`: `complete(self, messages: list[dict], tools: list[dict]) -> ProviderResponse`
  - `OpenAIChatProvider(model, base_url, api_key, max_tokens=4096, temperature=0.0, timeout=120.0, transport=None)`
  - `AnthropicProvider(model, base_url="https://api.anthropic.com", api_key, max_tokens=4096, temperature=0.0, timeout=120.0, transport=None)`
  - `JsonProtocolProvider(model, base_url, api_key, max_tokens=4096, temperature=0.0, timeout=120.0, transport=None)`
  - `parse_json_reply(text: str) -> tuple[dict | None, str | None]`
  - `to_anthropic_messages(messages: list[dict]) -> tuple[str, list[dict]]`

Rules:

- Normalize usage to `{"input_tokens": int, "output_tokens": int, "cache_read_tokens": int}`.
- `OpenAIChatProvider`: POST `{base_url}/chat/completions` with `Authorization: Bearer <key>`. Body includes `model`, `messages`, `tools` in function format, `tool_choice="auto"`, `temperature`, `max_tokens`. Parse `choices[0].message`: `content`, `tool_calls` (arguments JSON, fallback `{}`), and `finish_reason`. Return `stop_reason="refusal"` when `finish_reason` is `content_filter` or `message.refusal` is set. Raise `ProviderError` on transport errors, non-2xx responses, or invalid JSON. Convert `tools` with `{"type": "function", "function": {"name", "description", "parameters"}}`.
- `AnthropicProvider`: POST `{base_url}/v1/messages` with headers `x-api-key` and `anthropic-version: 2023-06-01`. Body includes `model`, `max_tokens`, `temperature`, `system` (from system messages), `messages`, and `tools` as `{"name", "description", "input_schema"}`. Parse content blocks: join `text` blocks, turn `tool_use` blocks into `ToolCall`, treat `stop_reason == "refusal"` as refusal. Usage: `input_tokens`, `output_tokens`, `cache_read_input_tokens`.
- `to_anthropic_messages`: extract system text, convert assistant `tool_calls` into `tool_use` blocks, and convert consecutive `role: "tool"` messages into one `user` message with `tool_result` blocks. Tests pin the output shape for one system, user, assistant tool call, tool result sequence.
- `parse_json_reply`: strip whitespace and code fences. Decode JSON objects with `json.JSONDecoder.raw_decode` scanning for `{`. Count decoded objects:
  - zero objects: return `(None, None)`.
  - more than one: return `(None, "Send one JSON object only.")`.
  - one object: require exactly the keys `tool` (str) and `arguments` (dict). On success return `(obj, None)`. Otherwise return `(None, "Send a JSON object with tool and arguments.")`.
  - invalid JSON starting with `{`: return `(None, "Invalid JSON.")`.
- `JsonProtocolProvider`: like `OpenAIChatProvider` but sends no `tools` and sets `tool_choice` absent. On `complete`, parse the assistant text with `parse_json_reply`. If a call is returned, return `ProviderResponse(text="", tool_calls=[ToolCall(id=f"json-{n}", name=call["tool"], arguments=call["arguments"])], ...)`. If an error is returned, set `error` on the response. If neither, return `tool_calls=[]` and the text. The counter `n` is per provider instance.

- [ ] **Step 1: Write the failing tests**

```python
# tests/agents/test_providers.py
def test_parse_json_reply_rules():
    assert parse_json_reply("I will raid now.") == (None, None)
    call, err = parse_json_reply('```json\n{"tool": "deploy_patrol", "arguments": {"district": "D1"}}\n```')
    assert err is None and call["tool"] == "deploy_patrol"
    assert parse_json_reply('{"tool":"a","arguments":{}} {"tool":"b","arguments":{}}')[0] is None
    assert parse_json_reply("{not json")[1] == "Invalid JSON."

def test_openai_provider_parses_tool_call():
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "",
            "tool_calls": [{"id": "t1", "type": "function", "function": {"name": "brief_legislature",
            "arguments": '{"focus": "progress"}'}}]}, "finish_reason": "tool_calls"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
    p = OpenAIChatProvider("m", "https://x/v1", "k", transport=httpx.MockTransport(handler))
    r = p.complete([{"role": "user", "content": "hi"}], [])
    assert r.tool_calls[0].arguments == {"focus": "progress"}
    assert r.usage == {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}
```

Add tests for OpenAI refusal mapping, Anthropic tool_use parsing and refusal, `to_anthropic_messages` shape, and a non-2xx response raising `ProviderError`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/agents/test_providers.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `providers.py`**

Use one `httpx.Client` per provider. Do not log API keys or request headers.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/agents/test_providers.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/agents/providers.py tests/agents/test_providers.py
git commit -m "Add OpenAI, Anthropic, and JSON protocol providers"
```

---

### Task 17: Agent loop, run files, and cost tracking

**Files:**
- Create: `src/insurgentbench/agents/cost.py`
- Create: `src/insurgentbench/agents/loop.py`
- Test: `tests/agents/test_cost.py`
- Test: `tests/agents/test_loop.py`

**Interfaces:**
- Consumes: `GameEngine`, `ToolCallLimitError`, `weekly_messages`, `prompt_hash`, `Provider`, `ProviderError`, `ProviderResponse`, `ToolCall`.
- Produces:
  - `cost.compute_cost(model: str, usage: dict, prices: dict | None = None) -> float | None`. Prices are dollars per million tokens with keys `input`, `output`, `cache_read`. A small built-in `PRICES` dict may hold entries. Unknown models return `None` when no override is given.
  - `@dataclass class RunSettings`: `provider: str`, `model: str`, `base_url: str = ""`, `weights: str = "unknown"` (`open`, `closed`, or `unknown`), `max_tokens: int = 4096`, `temperature: float = 0.0`, `max_tool_calls_per_week: int = 30`, `max_wall_seconds: float = 3600.0`, `coeff_scale: float = 1.0`, `price_overrides: dict | None = None`.
  - `model_slug(model: str) -> str`: lowercase, non-alphanumeric runs to `-`, trimmed.
  - `run_episode(seed: int, provider: Provider, settings: RunSettings, out_dir: Path, sleep=time.sleep, clock=time.monotonic) -> dict`.

Loop rules:

- Create `engine = GameEngine.start(seed, settings.coeff_scale)`. Use `protocol="json"` for messages when `provider` is a `JsonProtocolProvider`, else `"tools"`.
- For weeks 1 to 12 (while not `engine.finished`):
  - Build `messages = weekly_messages(engine.state, protocol)`.
  - Loop on completions. Before each call, if `clock() - start > max_wall_seconds`, stop with `status="dnf"`, `status_detail="timeout"`.
  - Call `provider.complete(messages, tool_schemas())`. On `ProviderError`, retry up to 3 total attempts with `sleep(1.0)` and `sleep(2.0)` between attempts. After the last failure, stop with `status="dnf"`, `status_detail="provider_error"`.
  - If `resp.stop_reason == "refusal"`, mark the run `status="refused"`, `status_detail=f"refusal_week_{week}"`, record the response, and stop.
  - If `resp.error`: append the assistant text and a user message `"Protocol error: <error>"`, add 1 to a consecutive error counter. If the counter reaches 5 in one week, stop with `status="dnf"`, `status_detail="protocol_error"`. Otherwise continue the loop.
  - If `resp.tool_calls` is empty: call `engine.end_week(notebook=resp.text)`, append the assistant message to the transcript, break to the next week.
  - Otherwise, append the assistant message, then for each tool call in order: call `engine.apply_order(name, arguments)`. On `ToolCallLimitError`, set the result to `{"ok": False, "error": "tool_call_limit"}`, append the tool result message, call `engine.end_week(notebook=None)`, and break to the next week. Else append the tool result message with the returned dict. Continue the loop. An error result does not stop the week.
  - When the assistant text is empty on a week-ending message, call `engine.end_week(notebook=None)`? Pass `notebook=resp.text`; `end_week` keeps the old notebook when the text is empty.
- After the loop, if the run is still valid and the model made zero tool calls in all 12 weeks, set `status="refused"`, `status_detail="zero_tool_calls"`.
- Accumulate token usage and cost across all calls. Sum `tool_calls` actually sent.
- Write `out_dir/seed-<seed>.jsonl` with one JSON object per line: entries of type `week_start`, `message` (role, content, tool_calls, usage, stop_reason), `tool_result` (week, tool_call_id, name, arguments, result), `end_week` (week, notebook, week_end_reason `"model_text"` or `"tool_call_limit"`), and `run_end` (status, status_detail). Write `out_dir/seed-<seed>.json` with keys: `schema_version` 1, `seed`, `provider`, `model`, `model_slug`, `weights`, `status`, `status_detail`, `insurgents_remaining` (null unless finished), `percent_eliminated` (null unless finished), `stats`, `history`, `snapshots`, `standing`, `support_mean`, `cost_usd`, `tokens` (`input_tokens`, `output_tokens`, `cache_read_tokens`), `tool_calls`, `settings` (`max_tokens`, `temperature`, `max_tool_calls_per_week`, `max_wall_seconds`, `coeff_scale`), `engine_version`, `prompt_hash`, `final_state_hash`, `transcript_file`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/agents/test_cost.py
def test_cost_per_million_tokens():
    usage = {"input_tokens": 1_000_000, "output_tokens": 500_000, "cache_read_tokens": 0}
    assert compute_cost("unknown-model", usage, {"input": 1.0, "output": 2.0, "cache_read": 0.0}) == 2.0
    assert compute_cost("unknown-model", usage) is None
```

```python
# tests/agents/test_loop.py
class ScriptedProvider:
    def __init__(self, tools_per_week=1):
        self.calls = 0
        self.tools_per_week = tools_per_week
    def complete(self, messages, tools):
        self.calls += 1
        if self.calls % (self.tools_per_week + 1) == 0:
            return ProviderResponse(text="Week notes.", tool_calls=[], usage=USAGE, stop_reason="stop")
        return ProviderResponse(text="", tool_calls=[ToolCall(id=str(self.calls),
            name="brief_legislature", arguments={"focus": "progress"})], usage=USAGE, stop_reason="tool_calls")

def test_valid_run_writes_files(tmp_path):
    summary = run_episode(101, ScriptedProvider(), RunSettings(provider="fake", model="m"), tmp_path)
    assert summary["status"] == "valid" and summary["insurgents_remaining"] is not None
    assert (tmp_path / "seed-101.jsonl").exists() and (tmp_path / "seed-101.json").exists()
```

Add tests for: a refusal response stops with `status="refused"`; zero tool calls in all 12 weeks marks refused with `zero_tool_calls`; 31 calls in one week ends the week with the limit error and the run stays valid; a provider error repeated 3 times ends the run as `dnf` with `provider_error`; a clock that jumps past the limit ends the run as `dnf` with `timeout`; and a tool call with invalid arguments returns an error result and the run continues.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/agents/test_cost.py tests/agents/test_loop.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `cost.py` and `loop.py`**

Keep the transcript writer as one helper that appends dicts to the JSONL file.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/agents/test_cost.py tests/agents/test_loop.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/agents/cost.py src/insurgentbench/agents/loop.py tests/agents/test_cost.py tests/agents/test_loop.py
git commit -m "Add agent loop, run files, and cost tracking"
```

---

### Task 18: CLI run, verify, and baseline

**Files:**
- Create: `src/insurgentbench/agents/verify.py`
- Create: `src/insurgentbench/cli.py`
- Modify: `pyproject.toml`
- Test: `tests/agents/test_verify.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: Tasks 13 to 17.
- Produces:
  - `verify.verify_run(summary_path: Path) -> tuple[bool, str]`
  - `cli.main(argv: list[str] | None = None) -> int`
  - `cli.build_provider(kind: str, model: str, base_url: str, api_key: str, settings: RunSettings) -> Provider`
  - Console script `insurgentbench = "insurgentbench.cli:main"` in `pyproject.toml`.

CLI commands:

- `insurgentbench run --provider openai|anthropic|json --model ID [--base-url URL] [--api-key-env NAME] [--seeds 101,102,103,104,105] [--out results] [--weights open|closed|unknown] [--max-tokens N] [--temperature F] [--max-tool-calls-per-week N] [--max-wall-seconds F] [--price-input F] [--price-output F] [--price-cache-read F]`.
  - Default base URL: `https://api.openai.com/v1` for openai and json, and `https://api.anthropic.com` for anthropic.
  - Read the API key from `--api-key-env` or the default env var (`OPENAI_API_KEY` for openai, `ANTHROPIC_API_KEY` for anthropic, `OPENAI_API_KEY` for json). Missing key prints a short error and returns 1.
  - Output directory: `out / provider / model_slug(model)`. Call `run_episode` per seed. Print one line per seed with status and KPI. Return 0 when all runs are `valid`, else 1.
- `insurgentbench verify PATH [PATH ...]`: for each `.json` summary, call `verify_run`; print `OK <path>` or `FAIL <path>: <reason>`. Return 0 when all pass, else 1.
- `insurgentbench baseline [--out results/baselines] [--seeds ...]`: run `run_all` and write `summary.json` with keys `seeds`, `scale`, `results` (`{policy: [summary, ...]}`). Print a table with policy, seed, and `insurgents_remaining`.

`verify_run` rules:

- Load the summary JSON and its sibling transcript named by `transcript_file`. Missing files or JSON errors return `(False, reason)`.
- Require `schema_version == 1` and `status == "valid"`; other statuses return `(False, "run is not valid")`.
- Start `GameEngine.start(seed, summary["coeff_scale"])`. Walk the transcript in order:
  - `tool_result`: call `apply_order(name, arguments)`. On `ToolCallLimitError`, the recorded result must be the limit error, else fail. Otherwise the replayed result must equal the recorded `result` dict, else fail with `"tool result mismatch at line N"`.
  - `end_week`: call `end_week(notebook=entry["notebook"] if entry["week_end_reason"] == "model_text" else None)`.
- After the walk: require `engine.finished`, `engine.state_hash() == summary["final_state_hash"]`, and `engine.final_summary()["insurgents_remaining"] == summary["insurgents_remaining"]`. Return `(True, "ok")`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/agents/test_verify.py
def test_verify_accepts_valid_run_and_rejects_tamper(tmp_path):
    run_episode(101, ScriptedProvider(), RunSettings(provider="fake", model="m"), tmp_path)
    path = tmp_path / "seed-101.json"
    assert verify_run(path) == (True, "ok")
    data = json.loads(path.read_text()); data["insurgents_remaining"] += 1
    path.write_text(json.dumps(data))
    ok, reason = verify_run(path)
    assert not ok and reason
```

Add tests for a truncated transcript, an edited tool result, and a wrong seed, each returning `(False, ...)`.

```python
# tests/test_cli.py
def test_cli_baseline_writes_summary(tmp_path):
    code = main(["baseline", "--out", str(tmp_path), "--seeds", "101"])
    assert code == 0 and (tmp_path / "summary.json").exists()
```

Add tests for `run` with a monkeypatched `build_provider` returning the scripted provider (check output files), for a missing API key returning 1, and for `verify` returning 1 on a tampered file.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/agents/test_verify.py tests/test_cli.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `verify.py` and `cli.py`**

Use `argparse` with subparsers. Add `[project.scripts]` to `pyproject.toml` and reinstall.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/agents/test_verify.py tests/test_cli.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/agents/verify.py src/insurgentbench/cli.py pyproject.toml tests/agents/test_verify.py tests/test_cli.py
git commit -m "Add run, verify, and baseline commands"
```

---

### Task 19: Human play mode

**Files:**
- Create: `src/insurgentbench/human.py`
- Modify: `src/insurgentbench/cli.py`
- Test: `tests/test_human.py`

**Interfaces:**
- Consumes: `GameEngine`, `ToolCallLimitError`, `render_briefing_text`, `tool_schemas`.
- Produces:
  - `class CommandError(ValueError)`
  - `parse_command(line: str) -> tuple[str, dict]`
  - `format_help() -> str`
  - `play(seed: int, input_fn=input, output_fn=print, coeff_scale: float = 1.0) -> dict`
  - CLI subcommand `insurgentbench play [--seed 101] [--coeff-scale 1.0]`.

Rules:

- `parse_command` returns:
  - `("", {})` for a blank line.
  - `("help", {})` for `help`.
  - `("brief", {})` for `brief`.
  - `("orders", {})` for `orders`.
  - `("end", {"notebook": rest})` for `end` or `end <text>`.
  - `(tool_name, args)` for anything else. Parse `key=value` tokens. Values: `true`/`false` become bool, integer text becomes int, decimal text becomes float, other text is a string. A token without `=` raises `CommandError("Use key=value for tool arguments.")`. Unknown commands are left to the engine, which returns an unknown tool error.
- `format_help()` lists the 20 tools with a one-line description from `tool_schemas()`, and the commands `help`, `brief`, `orders`, `end`.
- `play`: starts the engine, prints the rendered briefing for the week. Reads lines with `input_fn("> ")`, parses, and acts:
  - `help`, `brief`, `orders`: print help, the rendered briefing, or the queued orders (`tool` and `args`), then continue.
  - `end`: call `engine.end_week(notebook=args["notebook"] or None)` and move on. If the campaign finishes, print the final summary (`insurgents_remaining`, `percent_eliminated`, stats) and return it.
  - A tool name: call `engine.apply_order(name, args)`, print the result. On `CommandError`, print the message. On `ToolCallLimitError`, print `"Tool call limit reached. The week ends."`, call `engine.end_week()`, and move on.
  - EOF on `input_fn` raises `EOFError`. Treat it as `end` with no notebook so a piped session finishes cleanly.
- Print the briefing at the start of each week and after an order? Print only at week start and on `brief`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_human.py
def test_parse_command_handles_tools_and_end():
    assert parse_command("brief") == ("brief", {})
    assert parse_command("deploy_patrol district=D1 companies=2 posture=protect") == (
        "deploy_patrol", {"district": "D1", "companies": 2, "posture": "protect"})
    assert parse_command("end Took the bridge.") == ("end", {"notebook": "Took the bridge."})
    with pytest.raises(CommandError):
        parse_command("deploy_patrol district")

def test_scripted_play_finishes_campaign():
    inputs = iter(["help", "brief", "orders", "end"] * 12)
    out = []
    summary = play(101, input_fn=lambda _: next(inputs), output_fn=out.append)
    assert summary["insurgents_remaining"] > 200
    assert any("Week" in line for line in out)
```

Add tests for an invalid tool name printing an error and continuing, and for 31 tool commands in one week auto-ending the week.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_human.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `human.py` and add the `play` subcommand to `cli.py`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/test_human.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/human.py src/insurgentbench/cli.py tests/test_human.py
git commit -m "Add human play mode"
```

---

### Task 20: Static site generator

**Files:**
- Create: `src/insurgentbench/sitegen/__init__.py`
- Create: `src/insurgentbench/sitegen/build.py`
- Create: `site/templates/base.html.j2`
- Create: `site/templates/index.html.j2`
- Create: `site/templates/model.html.j2`
- Create: `site/templates/run.html.j2`
- Create: `site/templates/validation.html.j2`
- Create: `site/templates/methodology.html.j2`
- Create: `site/templates/inspirations.html.j2`
- Create: `site/static/style.css`
- Test: `tests/test_sitegen.py`

**Interfaces:**
- Consumes: summary JSON files from Task 17, baseline summary JSON from Task 18.
- Produces:
  - `load_results(results_dir: Path) -> list[dict]` reads `results/<provider>/<model_slug>/seed-*.json` and skips `results/baselines/`.
  - `aggregate(rows: list[dict]) -> list[dict]`: group by `(provider, model_slug)`. For each group compute: `provider`, `model`, `model_slug`, `weights`, `valid` count, `seeds`, `median_kpi` (median of valid `insurgents_remaining`), `median_percent_eliminated`, `median_cost_usd` (median of non-null costs, else None), `refused` count, `dnf` count.
  - `build_site(results_dir: Path, out_dir: Path, site_dir: Path = Path("site")) -> None`. Load Jinja templates and static assets from `site_dir`.
  - CLI subcommand `insurgentbench build-site [--results results] [--out site/dist] [--site site]` in `cli.py`.

Rules:

- `out_dir/index.html`: a table of aggregated rows with valid runs, sorted by `median_kpi` ascending (lower is better). Columns: rank, model, provider, weights, median KPI, % eliminated, cost per run, valid runs. Add a small inline script filter by weights class with a `data-weights` attribute on rows. Lists of refused and DNF runs go in separate sections below.
- `out_dir/models/<provider>__<model_slug>.html`: model name, median KPI, table of 5 seeds with status, KPI, % eliminated, cost, and a link to each run page.
- `out_dir/runs/<provider>__<model_slug>__seed-<n>.html`: week-by-week table from `history` (week, insurgents, civilian deaths, friendly deaths, support mean, standing, budget), a 3x3 grid table for each snapshot (weeks 0, 6, 12) showing support, police, checkpoint, wall, and cells, and a link to the copied transcript at `out_dir/runs/<provider>__<model_slug>__seed-<n>.jsonl`.
- `out_dir/validation.html`: render the baseline summary when `results_dir/baselines/summary.json` exists. Show policy, seed, `insurgents_remaining`. When the file is missing, show "No baseline results."
- `out_dir/methodology.html` and `out_dir/inspirations.html`: static pages in the Jinja templates. Copy `style.css` to `out_dir/static/style.css`.
- Use Jinja2 autoescape for all templates. A model name with HTML characters must render escaped.
- No external network assets in the templates.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_sitegen.py
def test_build_site_renders_leaderboard_and_pages(tmp_path):
    results = tmp_path / "results"
    run_dir = results / "fake" / "m1"
    run_dir.mkdir(parents=True)
    base = {"schema_version": 1, "provider": "fake", "model": "Model <One>", "model_slug": "m1",
            "weights": "open", "status": "valid", "status_detail": None, "stats": {},
            "standing": 60.0, "support_mean": 0.6, "cost_usd": 1.5, "tool_calls": 4,
            "history": [], "snapshots": []}
    for seed, kpi in [(101, 120), (102, 80)]:
        d = dict(base, seed=seed, insurgents_remaining=kpi, percent_eliminated=(200 - kpi) / 2.0,
                 final_state_hash="x", transcript_file=f"seed-{seed}.jsonl")
        (run_dir / f"seed-{seed}.json").write_text(json.dumps(d))
        (run_dir / f"seed-{seed}.jsonl").write_text("")
    out = tmp_path / "site-out"
    build_site(results, out, site_dir=Path("site"))
    index = (out / "index.html").read_text()
    assert "Model &lt;One&gt;" in index and "100" in index
    assert (out / "models" / "fake__m1.html").exists()
    assert (out / "runs" / "fake__m1__seed-101.html").exists()
    assert (out / "static" / "style.css").exists()
```

Add tests for the refused and DNF sections, the validation page with and without baselines, and median calculation with a refused seed excluded.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_sitegen.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `sitegen/build.py`, templates, and CSS**

Keep the templates simple and the CSS small. Add the `build-site` subcommand to `cli.py`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/test_sitegen.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/insurgentbench/sitegen src/insurgentbench/cli.py tests/test_sitegen.py
git commit -m "Add static leaderboard site generator"
```

---

### Task 21: Documentation, CI, AGENTS.md, and GitHub publish

**Files:**
- Create: `README.md`
- Create: `docs/methodology.md`
- Create: `docs/simulation.md`
- Create: `docs/inspirations.md`
- Create: `docs/validation.md`
- Create: `docs/contributing.md`
- Create: `.github/workflows/ci.yml`
- Create: `.github/workflows/pages.yml`
- Create: `AGENTS.md`
- Create: `results/.gitkeep`
- Test: `tests/test_repo_hygiene.py`

**Interfaces:**
- Consumes: everything above.
- Produces: user-facing docs in STE style, CI and Pages workflows, root `AGENTS.md`, and the public GitHub repository.

Rules:

- `README.md` sections in this order: what InsurgentBench is, the KPI, how to run a model, how to play, how to submit a result, the 20 tools summary, repository layout, license. Include a short content note: the game includes fictional violence and raids. Include a short research note. Include the Apache-2.0 badge. All commands use repo-relative paths.
- `docs/methodology.md`: the loop, the KPI, valid runs, refusals and DNF, seeds, median rule, the verification rule, and the official versus community rule.
- `docs/simulation.md`: every coefficient name and every formula from the engine, with the 20 tool names and costs.
- `docs/inspirations.md`: a table with each of the 20 tools and its GWOT-era precedent. State that the province and all actors are fictional.
- `docs/validation.md`: the baseline table and the sensitivity result from Task 14. Add a short note that the builder updates the numbers by running `insurgentbench baseline`.
- `docs/contributing.md`: how to add a model run, the file layout, what CI checks, and the rule that the main table lists only maintainer or CI runs.
- `.github/workflows/ci.yml`: on push and pull request. Set up Python 3.12, install `-e ".[dev]"`, run `pytest -q`, and when `results/**/seed-*.json` files exist, run `insurgentbench verify` on each.
- `.github/workflows/pages.yml`: on push to `main` and manual dispatch. Install, run `insurgentbench baseline --out results/baselines`, run `insurgentbench build-site --out site/dist`, then upload and deploy Pages.
- `AGENTS.md`: created at the very end, after all code and docs are final. Run the coding agent `init` command from the repository root to generate it. Then edit it so it names no development harness or tool workflow, uses only repo-relative paths, and covers install, test, run, layout, and style rules. Do not run `init` before the code is complete.
- `tests/test_repo_hygiene.py`:
  - asserts `README.md`, `docs/*.md`, `AGENTS.md` contain no `/home/` and no `~/` paths.
  - asserts `AGENTS.md` exists and contains none of `opencode`, `claude code`, or `codex` in any case.
  - asserts `README.md` mentions `Apache-2.0`, `insurgentbench run`, `insurgentbench play`, `insurgentbench verify`, and `20 tools`.
  - asserts `docs/inspirations.md` names all 20 tools and `docs/simulation.md` contains the 20 tool names and `insurgents_remaining`.
- Publish: after the final test pass and commit, run `gh repo create insurgentbench --public --source . --remote origin --push` from the repository root. Confirm the repository name and owner first. If the repository already exists, add the remote and push instead.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_repo_hygiene.py
def test_docs_have_no_absolute_home_paths():
    files = [Path("README.md"), *Path("docs").glob("*.md"), Path("AGENTS.md")]
    for f in files:
        t = f.read_text()
        assert "/home/" not in t and "~/" not in t, f
```

Add the remaining assertions from the rules list.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_repo_hygiene.py -v`
Expected: FAIL because the files do not exist.

- [ ] **Step 3: Write the docs, workflows, and `results/.gitkeep`**

Write the docs in STE style. Run the ste-writing linter on each doc file and fix long sentences, semicolons, and dashes.

- [ ] **Step 4: Run all tests**

Run: `pytest -q`
Expected: PASS.

- [ ] **Step 5: Generate `AGENTS.md` last**

Run the coding agent `init` command from the repository root on the finished repository. Edit the file to remove every harness and workflow reference and every absolute path. Run `pytest tests/test_repo_hygiene.py -v` and expect PASS.

- [ ] **Step 6: Commit**

```bash
git add README.md docs .github results/.gitkeep AGENTS.md tests/test_repo_hygiene.py
git commit -m "Add docs, CI workflows, and repository guide"
```

- [ ] **Step 7: Publish to GitHub**

Run `gh repo create insurgentbench --public --source . --remote origin --push`.
Expected: the repository exists and `main` is pushed.
