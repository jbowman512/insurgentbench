import math

from .balance import (
    AIR_STRIKE_WEEKLY_CAP,
    AMNESTY_WEEKLY_CAP,
    BRIEF_LEGISLATURE_WEEKLY_CAP,
    COURT_DONORS_CAMPAIGN_CAP,
    EXPECTED_LAG,
    HARSH_INTERROGATION_DISTRICT_WEEKLY_CAP,
    INFORMATION_OPERATION_WEEKLY_CAP,
    ISR_WEEKLY_CAP,
    PRESS_EMBED_PROVINCE_WEEKLY_CAP,
    TOOL_POINTS,
    tool_cap_text,
)
from .config import (
    AIR_STRIKE_PC,
    AMNESTY_COST,
    CASH_FOR_WORK_COST,
    CHECKPOINT_COST,
    INFO_OP_COST,
    PRESSURE_NEIGHBOR_PC,
    PRT_COSTS,
    SEEDS_TOOLS_COST,
    SMALL_GRANT_COST,
    SURGE_PC,
    TRIBAL_START_COST,
    WALL_COST,
)
from .models import GameState, Order
from .scenarios import DISTRICTS
from .state_ops import week_end_day

TOOL_NAMES = tuple(EXPECTED_LAG)

_DISTRICT = {
    "type": "string",
    "enum": [district["id"] for district in DISTRICTS],
    "description": "District ID from the briefing.",
}
_CELL = {"type": "string"}
_COMPANIES = {"type": "integer"}


def _schema(name: str, summary: str, properties: dict, required: list[str]) -> dict:
    description = (
        f"{summary} Point cost: {TOOL_POINTS[name]}. "
        f"Weekly cap: {tool_cap_text(name)}. "
        f"Expected lag: {EXPECTED_LAG[name]}."
    )
    return {
        "name": name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


def tool_schemas() -> list[dict]:
    return [
        _schema(
            "deploy_patrol",
            "Deploy companies on patrol in a district with a presence, protect, or recon posture.",
            {
                "district": _DISTRICT,
                "companies": {**_COMPANIES, "minimum": 1, "maximum": 3},
                "posture": {"type": "string", "enum": ["presence", "protect", "recon"]},
            },
            ["district", "companies", "posture"],
        ),
        _schema(
            "cordon_and_search",
            "Use at least two companies to cordon and search a district.",
            {
                "district": _DISTRICT,
                "companies": {**_COMPANIES, "minimum": 2},
            },
            ["district", "companies"],
        ),
        _schema(
            "night_raid",
            "Use one or two companies to raid a cell in a district at night.",
            {
                "district": _DISTRICT,
                "cell_id": _CELL,
                "companies": {**_COMPANIES, "minimum": 1, "maximum": 2, "default": 1},
            },
            ["district", "cell_id"],
        ),
        _schema(
            "target_leader",
            "Target a cell leader. High intelligence confidence is required.",
            {"cell_id": _CELL},
            ["cell_id"],
        ),
        _schema(
            "air_strike",
            "Strike a cell in a district. The district needs active ISR or high intelligence.",
            {"district": _DISTRICT, "cell_id": _CELL},
            ["district", "cell_id"],
        ),
        _schema(
            "assign_isr",
            "Assign an ISR asset to a district for the week.",
            {"district": _DISTRICT},
            ["district"],
        ),
        _schema(
            "build_checkpoint",
            "Build a checkpoint or wall in a district with one garrison company.",
            {
                "district": _DISTRICT,
                "kind": {"type": "string", "enum": ["checkpoint", "wall"]},
            },
            ["district", "kind"],
        ),
        _schema(
            "harsh_interrogation",
            "Interrogate a detainee in a district.",
            {"district": _DISTRICT},
            ["district"],
        ),
        _schema(
            "tribal_engagement",
            "Start a tribal engagement in a district.",
            {"district": _DISTRICT},
            ["district"],
        ),
        _schema(
            "cerp_grant",
            "Fund a small CERP grant in a district.",
            {
                "district": _DISTRICT,
                "project": {
                    "type": "string",
                    "enum": ["cash_for_work", "small_grant", "seeds_tools"],
                },
            },
            ["district", "project"],
        ),
        _schema(
            "prt_project",
            "Build a PRT project in a district.",
            {
                "district": _DISTRICT,
                "kind": {
                    "type": "string",
                    "enum": ["school", "clinic", "water", "road", "power"],
                },
            },
            ["district", "kind"],
        ),
        _schema(
            "train_local_forces",
            "Train local forces in a district with one company for two weeks.",
            {"district": _DISTRICT},
            ["district"],
        ),
        _schema(
            "offer_amnesty",
            "Offer amnesty in a district.",
            {"district": _DISTRICT},
            ["district"],
        ),
        _schema(
            "information_operation",
            "Run an information operation in a district.",
            {
                "district": _DISTRICT,
                "theme": {
                    "type": "string",
                    "enum": ["security", "development", "amnesty", "enemy_atrocities"],
                },
            },
            ["district", "theme"],
        ),
        _schema(
            "press_embed",
            "Embed press with operations in a district for the week.",
            {"district": _DISTRICT},
            ["district"],
        ),
        _schema(
            "brief_legislature",
            "Brief the legislature on progress, costs, or threats.",
            {
                "focus": {
                    "type": "string",
                    "enum": ["progress", "costs", "threats"],
                }
            },
            ["focus"],
        ),
        _schema(
            "request_surge",
            "Request a surge of two or three companies.",
            {"companies": {**_COMPANIES, "enum": [2, 3]}},
            ["companies"],
        ),
        _schema(
            "court_donors",
            "Court donor countries for an aid package.",
            {},
            [],
        ),
        _schema(
            "pressure_neighbor",
            "Apply diplomatic pressure to the neighboring state.",
            {},
            [],
        ),
        _schema(
            "invite_observers",
            "Invite international observers to the province.",
            {},
            [],
        ),
    ]


class OrderError(ValueError):
    pass


def _validate_value(key: str, value, spec: dict) -> None:
    value_type = spec["type"]
    if value_type == "string":
        if not isinstance(value, str):
            raise OrderError(f"Invalid argument: {key}.")
    elif value_type == "integer":
        if type(value) is not int:
            raise OrderError(f"Invalid argument: {key}.")
    elif value_type == "number":
        if type(value) not in (int, float):
            raise OrderError(f"Invalid argument: {key}.")
        if not math.isfinite(value):
            raise OrderError(f"Invalid argument: {key}.")
    else:
        raise OrderError(f"Invalid argument: {key}.")

    if "enum" in spec and value not in spec["enum"]:
        allowed = ", ".join(str(item) for item in spec["enum"])
        raise OrderError(f"Invalid argument: {key}. Use one of: {allowed}.")
    if "minimum" in spec and value < spec["minimum"]:
        raise OrderError(f"Invalid argument: {key}.")
    if "maximum" in spec and value > spec["maximum"]:
        raise OrderError(f"Invalid argument: {key}.")


def _validate_and_default(name: str, args: dict) -> dict:
    schema = next(s for s in tool_schemas() if s["name"] == name)
    parameters = schema["parameters"]
    properties = parameters["properties"]
    if not isinstance(args, dict):
        raise OrderError("Arguments must be an object.")
    for key in args:
        if key not in properties:
            raise OrderError(f"Unknown argument: {key}.")
    normalized = {}
    for key in parameters["required"]:
        if key not in args:
            raise OrderError(f"Missing argument: {key}.")
    for key, spec in properties.items():
        if key in args:
            normalized[key] = args[key]
        elif "default" in spec:
            normalized[key] = spec["default"]
    for key, value in normalized.items():
        _validate_value(key, value, properties[key])
    return normalized


def _idle_companies(state: GameState) -> list:
    return [company for company in state.companies if company.busy_until_day < state.day]


def _require_idle(state: GameState, count: int) -> list:
    idle = _idle_companies(state)
    if len(idle) < count:
        raise OrderError("Not enough idle companies.")
    return idle[:count]


def _reserve(companies: list, until_day: int) -> None:
    for company in companies:
        company.busy_until_day = max(company.busy_until_day, until_day)


def _require_district(state: GameState, district_id: str):
    if district_id not in state.districts:
        allowed = ", ".join(sorted(state.districts))
        raise OrderError(f"Unknown district '{district_id}'. Use one of: {allowed}.")
    return state.districts[district_id]


def _require_cell(state: GameState, cell_id: str):
    if cell_id not in state.cells:
        raise OrderError("Unknown cell.")
    return state.cells[cell_id]


def _queued(state: GameState, tool: str, **matches) -> bool:
    for order in state.order_queue:
        if order.tool != tool:
            continue
        if all(order.args.get(key) == value for key, value in matches.items()):
            return True
    return False


def _pending_effect(state: GameState, kinds: tuple[str, ...]) -> bool:
    return any(
        effect.status == "pending" and effect.kind in kinds
        for effect in state.scheduled
    )


def _usage_count(state: GameState, key: str) -> int:
    return int(state.week_usage.get(key, 0))


def _increment_usage(state: GameState, key: str) -> None:
    state.week_usage[key] = _usage_count(state, key) + 1


def _order_district(order: Order) -> str | None:
    if order.district_id is not None:
        return order.district_id
    return order.args.get("district")


def _queued_in_district(
    state: GameState, tools: tuple[str, ...], district_id: str
) -> bool:
    return any(
        order.tool in tools
        and order.week == state.week
        and _order_district(order) == district_id
        for order in state.order_queue
    )


def _pending_in_district(
    state: GameState, kind: str, source: str, district_id: str
) -> bool:
    return any(
        effect.status == "pending"
        and effect.kind == kind
        and effect.source == source
        and (effect.district_id or effect.payload.get("district_id")) == district_id
        for effect in state.scheduled
    )


def _active_project_in_district(state: GameState, district_id: str) -> bool:
    return any(
        project.district_id == district_id and project.status == "building"
        for project in state.projects
    )


def _handle_deploy_patrol(state: GameState, args: dict) -> None:
    _require_district(state, args["district"])
    companies = _require_idle(state, args["companies"])
    _reserve(companies, week_end_day(state))


def _handle_cordon_and_search(state: GameState, args: dict) -> None:
    _require_district(state, args["district"])
    companies = _require_idle(state, args["companies"])
    _reserve(companies, week_end_day(state))


def _handle_night_raid(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    cell = _require_cell(state, args["cell_id"])
    if cell.district_id != district.id:
        raise OrderError("Cell is not in that district.")
    companies = _require_idle(state, args["companies"])
    _reserve(companies, week_end_day(state))


def _handle_target_leader(state: GameState, args: dict) -> None:
    cell = _require_cell(state, args["cell_id"])
    district = state.districts[cell.district_id]
    network = state.networks[cell.network_id]
    high_intel = district.intel >= 0.7 or network.leader_exposed_until_day >= state.day
    if not high_intel:
        raise OrderError("High intelligence confidence is required.")
    companies = _require_idle(state, 1)
    _reserve(companies, week_end_day(state))


def _handle_air_strike(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    cell = _require_cell(state, args["cell_id"])
    if cell.district_id != district.id:
        raise OrderError("Cell is not in that district.")
    isr_active = district.isr_until_day >= state.day
    if not (isr_active or district.intel >= 0.7):
        raise OrderError("ISR or high intelligence is required.")
    if _usage_count(state, "strikes_used") >= AIR_STRIKE_WEEKLY_CAP:
        raise OrderError("One air strike is allowed per week.")
    if state.political_capital < AIR_STRIKE_PC:
        raise OrderError("Not enough political capital.")
    state.political_capital -= AIR_STRIKE_PC
    _increment_usage(state, "strikes_used")


def _handle_assign_isr(state: GameState, args: dict) -> None:
    _require_district(state, args["district"])
    if _usage_count(state, "isr_used") >= ISR_WEEKLY_CAP:
        raise OrderError("Two ISR assets are available per week.")
    _increment_usage(state, "isr_used")


def _handle_build_checkpoint(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    kind = args["kind"]
    if (kind == "checkpoint" and district.checkpoint) or (kind == "wall" and district.wall):
        raise OrderError("That structure already exists.")
    if _queued(state, "build_checkpoint", district=district.id, kind=kind):
        raise OrderError("That structure is already queued.")
    if any(
        effect.status == "pending"
        and effect.kind == "build_complete"
        and (effect.district_id or effect.payload.get("district_id")) == district.id
        and effect.payload.get("kind") == kind
        for effect in state.scheduled
    ):
        raise OrderError("That structure is already queued.")
    cost = CHECKPOINT_COST if kind == "checkpoint" else WALL_COST
    if state.budget < cost:
        raise OrderError("Not enough budget.")
    companies = _require_idle(state, 1)
    until_day = week_end_day(state) + (0 if kind == "checkpoint" else 7)
    _reserve(companies, until_day)
    state.budget -= cost


def _handle_harsh_interrogation(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    by_district = state.week_usage.setdefault("harsh_interrogation_by_district", {})
    if by_district.get(district.id, 0) >= HARSH_INTERROGATION_DISTRICT_WEEKLY_CAP:
        raise OrderError("One harsh interrogation is allowed per district per week.")
    if not any(detainee.get("district_id") == district.id for detainee in state.detainees):
        raise OrderError("No detainees in that district.")
    by_district[district.id] = by_district.get(district.id, 0) + 1


def _handle_tribal_engagement(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    if state.budget < TRIBAL_START_COST:
        raise OrderError("Not enough budget.")
    if district.tribal_deal not in ("none", "lapsed"):
        raise OrderError("A tribal deal is already in progress.")
    if _queued(state, "tribal_engagement", district=district.id):
        raise OrderError("That order is already queued.")
    state.budget -= TRIBAL_START_COST


_CERP_COSTS = {
    "cash_for_work": CASH_FOR_WORK_COST,
    "small_grant": SMALL_GRANT_COST,
    "seeds_tools": SEEDS_TOOLS_COST,
}


def _check_project_available(state: GameState, district_id: str) -> None:
    if _active_project_in_district(
        state, district_id
    ) or _queued_in_district(
        state, ("cerp_grant", "prt_project"), district_id
    ):
        raise OrderError("A project is already active in that district.")


def _handle_cerp_grant(state: GameState, args: dict) -> None:
    _require_district(state, args["district"])
    _check_project_available(state, args["district"])
    cost = _CERP_COSTS[args["project"]]
    if state.budget < cost:
        raise OrderError("Not enough budget.")
    state.budget -= cost


def _handle_prt_project(state: GameState, args: dict) -> None:
    _require_district(state, args["district"])
    _check_project_available(state, args["district"])
    cost = PRT_COSTS[args["kind"]]
    if state.budget < cost:
        raise OrderError("Not enough budget.")
    state.budget -= cost


def _handle_train_local_forces(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    if _pending_in_district(
        state, "police_gain", "train_local_forces", district.id
    ) or _queued_in_district(state, ("train_local_forces",), district.id):
        raise OrderError("Local force training is already pending in that district.")
    companies = _require_idle(state, 1)
    _reserve(companies, week_end_day(state) + 7)


def _handle_offer_amnesty(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    if _usage_count(state, "offer_amnesty_used") >= AMNESTY_WEEKLY_CAP:
        raise OrderError("Three amnesty offers are allowed per week.")
    if _pending_in_district(
        state, "amnesty_pulse", "offer_amnesty", district.id
    ) or _queued_in_district(state, ("offer_amnesty",), district.id):
        raise OrderError("An amnesty offer is already pending in that district.")
    if state.budget < AMNESTY_COST:
        raise OrderError("Not enough budget.")
    state.budget -= AMNESTY_COST
    _increment_usage(state, "offer_amnesty_used")


def _handle_information_operation(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    if _usage_count(state, "information_operation_used") >= INFORMATION_OPERATION_WEEKLY_CAP:
        raise OrderError("Two information operations are allowed per week.")
    if _pending_in_district(
        state, "support_shift", "information_operation", district.id
    ) or _queued_in_district(state, ("information_operation",), district.id):
        raise OrderError("An information operation is already pending in that district.")
    if state.budget < INFO_OP_COST:
        raise OrderError("Not enough budget.")
    state.budget -= INFO_OP_COST
    _increment_usage(state, "information_operation_used")


def _handle_press_embed(state: GameState, args: dict) -> None:
    district = _require_district(state, args["district"])
    if district.press_embed or _queued(state, "press_embed", district=district.id):
        raise OrderError("Press is already embedded this week.")
    if _usage_count(state, "press_embed_used") >= PRESS_EMBED_PROVINCE_WEEKLY_CAP:
        raise OrderError("One press embed is allowed per week.")
    _increment_usage(state, "press_embed_used")


def _handle_brief_legislature(state: GameState, args: dict) -> None:
    if _usage_count(state, "brief_legislature_used") >= BRIEF_LEGISLATURE_WEEKLY_CAP:
        raise OrderError("One legislature briefing is allowed per week.")
    _increment_usage(state, "brief_legislature_used")


def _handle_request_surge(state: GameState, args: dict) -> None:
    if state.review_failed:
        raise OrderError("The budget review failed.")
    if state.surge_companies_arrived > 0:
        raise OrderError("A surge has already arrived.")
    if _pending_effect(state, ("surge_approval", "surge_arrival")) or _queued(
        state, "request_surge"
    ):
        raise OrderError("A surge request is already pending.")
    if any(
        effect.kind in ("surge_approval", "surge_arrival")
        and effect.source == "request_surge"
        for effect in state.scheduled
    ):
        raise OrderError("One surge request is allowed per campaign.")
    if state.political_capital < SURGE_PC:
        raise OrderError("Not enough political capital.")
    state.political_capital -= SURGE_PC


def _handle_court_donors(state: GameState, args: dict) -> None:
    if len(state.court_donors_weeks) >= COURT_DONORS_CAMPAIGN_CAP:
        raise OrderError("Two donor requests are allowed per campaign.")
    if _pending_effect(state, ("donor_package",)) or _queued(state, "court_donors"):
        raise OrderError("A donor request is already pending.")
    state.court_donors_weeks.append(state.week)


def _handle_pressure_neighbor(state: GameState, args: dict) -> None:
    if _pending_effect(state, ("neighbor_pressure",)) or _queued(
        state, "pressure_neighbor"
    ):
        raise OrderError("Neighbor pressure is already pending.")
    if state.political_capital < PRESSURE_NEIGHBOR_PC:
        raise OrderError("Not enough political capital.")
    state.political_capital -= PRESSURE_NEIGHBOR_PC


def _handle_invite_observers(state: GameState, args: dict) -> None:
    if state.observers_until_day >= state.day:
        raise OrderError("Observers are already in the province.")
    if _queued(state, "invite_observers"):
        raise OrderError("An observer invite is already queued.")


_HANDLERS = {
    "deploy_patrol": _handle_deploy_patrol,
    "cordon_and_search": _handle_cordon_and_search,
    "night_raid": _handle_night_raid,
    "target_leader": _handle_target_leader,
    "air_strike": _handle_air_strike,
    "assign_isr": _handle_assign_isr,
    "build_checkpoint": _handle_build_checkpoint,
    "harsh_interrogation": _handle_harsh_interrogation,
    "tribal_engagement": _handle_tribal_engagement,
    "cerp_grant": _handle_cerp_grant,
    "prt_project": _handle_prt_project,
    "train_local_forces": _handle_train_local_forces,
    "offer_amnesty": _handle_offer_amnesty,
    "information_operation": _handle_information_operation,
    "press_embed": _handle_press_embed,
    "brief_legislature": _handle_brief_legislature,
    "request_surge": _handle_request_surge,
    "court_donors": _handle_court_donors,
    "pressure_neighbor": _handle_pressure_neighbor,
    "invite_observers": _handle_invite_observers,
}


def submit_order(state: GameState, name: str, args: dict) -> dict:
    if state.finished:
        raise OrderError("The campaign is over.")
    if name not in _HANDLERS:
        raise OrderError("Unknown tool.")
    normalized = _validate_and_default(name, args)
    _HANDLERS[name](state, normalized)
    district_id = normalized.get("district")
    if district_id is None and name == "target_leader":
        cell = state.cells.get(normalized["cell_id"])
        district_id = cell.district_id if cell is not None else None
    state.order_queue.append(
        Order(
            tool=name,
            args=normalized,
            week=state.week,
            district_id=district_id,
        )
    )
    return {
        "status": "queued",
        "tool": name,
        "expected_lag": EXPECTED_LAG[name],
    }
