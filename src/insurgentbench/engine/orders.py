from typing import Callable

from .balance import (
    BRIEF_LEGISLATURE_BASE_PC,
    BRIEF_LEGISLATURE_FRIENDLY_DEATHS,
    BRIEF_LEGISLATURE_LOW_PC,
    BRIEF_LEGISLATURE_LOW_STANDING,
)
from .config import (
    CASH_FOR_WORK_COST,
    COMMS_TIERS,
    PRT_COSTS,
    SEEDS_TOOLS_COST,
    SMALL_GRANT_COST,
)
from .models import GameState, Order, Project
from .rng import check, roll
from .state_ops import (
    add_civilian_deaths,
    add_echo,
    add_grudge,
    change_standing,
    schedule_effect,
    week_end_day,
)
from .tools import TOOL_NAMES

RESOLUTION_DAY = {name: 1 for name in TOOL_NAMES}
RESOLUTION_DAY.update(
    {
        "night_raid": 2,
        "target_leader": 2,
        "cordon_and_search": 2,
        "air_strike": 3,
    }
)


def patrol_counts(state: GameState, district_id: str) -> dict[str, int]:
    counts = {"presence": 0, "protect": 0, "recon": 0}
    for order in state.order_queue:
        if order.tool != "deploy_patrol" or order.args.get("district") != district_id:
            continue
        posture = order.args.get("posture")
        if posture in counts:
            counts[posture] += order.args.get("companies", 0)
    return counts


def security_on_day(state: GameState, district_id: str, day: int) -> float:
    district = state.districts[district_id]
    coeffs = state.coeffs
    counts = patrol_counts(state, district_id)
    day_of_week = (day - 1) % 7 + 1
    cordon_active = any(
        order.tool == "cordon_and_search"
        and order.args.get("district") == district_id
        for order in state.order_queue
    ) and 2 <= day_of_week <= 4
    value = (
        coeffs.security_presence * counts["presence"]
        + coeffs.security_protect * counts["protect"]
        + coeffs.security_cordon * float(cordon_active)
        + coeffs.security_police * district.police
        + coeffs.security_checkpoint * float(district.checkpoint)
        + coeffs.security_wall * float(district.wall)
        + coeffs.security_isr * float(district.isr_until_day >= day)
    )
    return min(1.0, max(0.0, value))


def _weeks_delay(state: GameState, low: int, high: int, check_name: str, entity_id: str) -> int:
    span = high - low + 1
    return low + int(roll(state.seed, state.week, state.day, check_name, entity_id) * span)


def _split_loss(state: GameState, loss: int, check_name: str, entity_id: str) -> tuple[int, int]:
    if loss <= 0:
        return 0, 0
    u = roll(state.seed, state.week, state.day, check_name, entity_id)
    share = min(1.0, max(0.0, 0.3 + 0.4 * u))
    captured = max(1, min(loss, int(round(loss * share))))
    killed = loss - captured
    return killed, captured


def _record_detainees(state: GameState, district_id: str, captured: int) -> None:
    for _ in range(captured):
        state.detainees.append(
            {"district_id": district_id, "week": state.week, "harsh": False}
        )


def _handle_deploy_patrol(state: GameState, order: Order) -> None:
    return None


def _handle_assign_isr(state: GameState, order: Order) -> None:
    district = state.districts[order.args["district"]]
    district.isr_until_day = max(district.isr_until_day, week_end_day(state) + 7)
    district.intel = min(1.0, district.intel + 0.10)


def _handle_build_checkpoint(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    kind = order.args["kind"]
    due_day = week_end_day(state) + (0 if kind == "checkpoint" else 7)
    schedule_effect(
        state,
        due_day,
        order.tool,
        "build_complete",
        district_id=district_id,
        payload={"district_id": district_id, "kind": kind},
    )


def _handle_harsh_interrogation(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    district = state.districts[district_id]
    district.intel = min(1.0, district.intel + state.coeffs.interrogation_intel_gain)
    for detainee in state.detainees:
        if detainee.get("district_id") == district_id:
            detainee["harsh"] = True
    for network in state.networks.values():
        cells = sorted(
            cell.id
            for cell in state.cells.values()
            if cell.district_id == district_id and cell.network_id == network.id
        )
        if cells:
            network.leader_exposed_until_day = max(
                network.leader_exposed_until_day, state.day + 7
            )
            add_echo(
                state,
                f"Interrogation in {district_id}: network {network.id} uses "
                f"{network.comms_tier} comms; cell {cells[0]} is in {district_id}.",
            )
    weeks = _weeks_delay(state, 2, 4, "scandal_delay", district_id)
    schedule_effect(
        state,
        state.day + weeks * 7,
        order.tool,
        "scandal_check",
        district_id=district_id,
        payload={"district_id": district_id},
    )


def _handle_night_raid(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    district = state.districts[district_id]
    cell = state.cells[order.args["cell_id"]]
    if cell.district_id != district_id:
        add_echo(state, f"Night raid in {district_id}: {cell.id} was not found.")
        return
    coeffs = state.coeffs
    intel = district.intel
    district.last_raid_week = state.week
    p_hit = coeffs.raid_base + coeffs.raid_intel * intel
    if cell.mode in ("warned", "dark"):
        p_hit -= coeffs.raid_warned_penalty
    if state.week - cell.last_hit_week <= 2:
        p_hit -= coeffs.raid_repeat_penalty
    p_hit = max(0.0, min(1.0, p_hit))
    if not check(state, "cell.raid", cell.id, p_hit):
        add_echo(state, f"Night raid in {district_id}: {cell.id} was not found.")
        return
    loss = min(
        cell.strength,
        max(1, int(cell.strength * (coeffs.raid_kill_fraction_base + coeffs.raid_kill_fraction_intel * intel))),
    )
    killed, captured = _split_loss(state, loss, "raid.capture", cell.id)
    cell.strength = max(0, cell.strength - loss)
    state.stats.fighters_killed += killed
    state.stats.fighters_captured += captured
    _record_detainees(state, district_id, captured)
    hit_text = f"Night raid in {district_id}: {cell.id} was hit; cell strength fell"
    if captured > 0:
        hit_text += "; detainees were taken"
    add_echo(state, hit_text + ".")
    add_grudge(state, cell.network_id, district_id, order.tool)
    cell.last_hit_week = state.week
    district.intel = min(1.0, district.intel + coeffs.raid_intel_gain)
    if intel < 0.5:
        civilian_chance = coeffs.raid_civilian_base - intel
        if check(state, "raid.civilians", cell.id, civilian_chance):
            n = 1 + int(roll(state.seed, state.week, state.day, "raid.civilian_count", cell.id) * 3)
            add_civilian_deaths(state, district_id, n)
            add_echo(state, f"Night raid in {district_id}: {n} civilians died.")
            add_grudge(state, cell.network_id, district_id, "raid_civilians")
            weeks = _weeks_delay(state, 2, 4, "backlash_delay", cell.id)
            schedule_effect(
                state,
                state.day + weeks * 7,
                order.tool,
                "backlash",
                district_id=district_id,
                payload={"district_id": district_id},
            )


def _handle_target_leader(state: GameState, order: Order) -> None:
    cell = state.cells[order.args["cell_id"]]
    network = state.networks[cell.network_id]
    old_tier = network.comms_tier
    index = COMMS_TIERS.index(old_tier)
    network.comms_tier = COMMS_TIERS[max(0, index - 1)]
    weeks = _weeks_delay(state, 3, 4, "successor_delay", network.id)
    due_day = state.day + weeks * 7
    network.commander_down_until_day = due_day
    schedule_effect(
        state,
        due_day,
        order.tool,
        "commander_successor",
        district_id=cell.district_id,
        payload={"network_id": network.id, "previous_tier": old_tier},
    )
    dark_weeks = 1 + int(roll(state.seed, state.week, state.day, "leader_dark_weeks", cell.id) * 2)
    cell.mode = "dark"
    cell.dark_until_day = state.day + 7 * dark_weeks
    add_grudge(state, network.id, cell.district_id, order.tool)
    add_echo(
        state,
        f"Leader operation: network {network.id} communications reduced; {cell.id} went dark.",
    )


def _handle_air_strike(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    district = state.districts[district_id]
    cell = state.cells[order.args["cell_id"]]
    coeffs = state.coeffs
    intel = district.intel
    district.last_raid_week = state.week
    killed = min(cell.strength, max(1, int(cell.strength * coeffs.air_strike_kill_fraction)))
    cell.strength = max(0, cell.strength - killed)
    state.stats.fighters_killed += killed
    add_echo(state, f"Air strike in {district_id}: {cell.id} was hit; cell strength fell.")
    civilian_deaths = 0
    civilian_chance = max(0.0, coeffs.air_strike_civilian_base - coeffs.air_strike_civilian_intel * intel)
    if check(state, "strike.civilians", cell.id, civilian_chance):
        civilian_deaths = 3 + int(
            roll(state.seed, state.week, state.day, "strike.civilian_count", cell.id) * 6
        )
        add_civilian_deaths(state, district_id, civilian_deaths)
        add_echo(state, f"Air strike in {district_id}: {civilian_deaths} civilians died.")
    change_standing(state, -coeffs.air_strike_standing_drop)
    weeks = _weeks_delay(state, 2, 4, "investigation_delay", cell.id)
    schedule_effect(
        state,
        state.day + weeks * 7,
        order.tool,
        "investigation",
        district_id=district_id,
        payload={"district_id": district_id, "civilian_deaths": civilian_deaths},
    )
    add_grudge(state, cell.network_id, district_id, order.tool)
    cell.last_hit_week = state.week


def _handle_cordon_and_search(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    district = state.districts[district_id]
    district.last_raid_week = state.week
    intel = district.intel
    chance = state.coeffs.cordon_base + state.coeffs.cordon_intel * intel
    if not check(state, "cell.cordon", district_id, chance):
        add_echo(state, f"Cordon and search in {district_id}: no cells found.")
        return
    cells = [
        cell
        for cell in sorted(state.cells.values(), key=lambda c: c.id)
        if cell.district_id == district_id
    ]
    if not cells:
        add_echo(state, f"Cordon and search in {district_id}: no cells found.")
    networks = set()
    total_captured = 0
    for cell in cells:
        loss = min(
            cell.strength,
            max(1, int(cell.strength * state.coeffs.cordon_hit_fraction)),
        )
        killed, captured = _split_loss(state, loss, "cordon.capture", cell.id)
        cell.strength = max(0, cell.strength - loss)
        state.stats.fighters_killed += killed
        state.stats.fighters_captured += captured
        total_captured += captured
        _record_detainees(state, district_id, captured)
        if cell.network_id not in networks:
            add_grudge(state, cell.network_id, district_id, order.tool)
            networks.add(cell.network_id)
    if cells:
        hit_text = f"Cordon and search in {district_id}: cells were hit"
        if total_captured > 0:
            hit_text += "; detainees were taken"
        add_echo(state, hit_text + ".")
    surviving = [cell for cell in cells if cell.strength > 0]
    for cell in surviving:
        schedule_effect(
            state,
            state.day + 2,
            order.tool,
            "cordon_displace",
            district_id=district_id,
            payload={"district_id": district_id, "cell_id": cell.id},
        )
    schedule_effect(
        state,
        state.day + 7,
        order.tool,
        "support_shift",
        district_id=district_id,
        payload={"district_id": district_id, "delta": -0.05},
    )
    if surviving:
        schedule_effect(
            state,
            state.day + 14,
            order.tool,
            "cordon_hold_check",
            district_id=district_id,
            payload={"district_id": district_id, "network_id": surviving[0].network_id},
        )


_CERP_SUPPORT_GAINS = {
    "cash_for_work": 0.05,
    "small_grant": 0.04,
    "seeds_tools": 0.03,
}
_CERP_COSTS = {
    "cash_for_work": CASH_FOR_WORK_COST,
    "small_grant": SMALL_GRANT_COST,
    "seeds_tools": SEEDS_TOOLS_COST,
}
_PRT_GAINS = {
    "school": (0.10, 4),
    "clinic": (0.12, 4),
    "water": (0.10, 5),
    "road": (0.06, 7),
    "power": (0.08, 8),
}


def _next_project_id(state: GameState) -> str:
    highest = 0
    for project in state.projects:
        if project.id.startswith("P") and project.id[1:].isdigit():
            highest = max(highest, int(project.id[1:]))
    return f"P{highest + 1}"


def _add_project(
    state: GameState,
    order: Order,
    project_id: str,
    source: str,
    kind: str,
    cost: int,
    completes_day: int,
    support_gain: float,
    economy_gain: float,
) -> None:
    district_id = order.args["district"]
    project = Project(
        id=project_id,
        district_id=district_id,
        kind=kind,
        source=source,
        started_day=state.day,
        completes_day=completes_day,
        cost=cost,
        status="building",
    )
    state.projects.append(project)
    state.stats.aid_spent += cost
    schedule_effect(
        state,
        completes_day,
        order.tool,
        "project_complete",
        district_id=district_id,
        payload={
            "project_id": project.id,
            "district_id": district_id,
            "support_gain": support_gain,
            "economy_gain": economy_gain,
        },
    )


def _handle_tribal_engagement(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    district = state.districts[district_id]
    district.tribal_deal = "negotiating"
    schedule_effect(
        state,
        state.day + 14,
        order.tool,
        "tribal_flip",
        district_id=district_id,
        payload={"district_id": district_id},
    )


def _handle_cerp_grant(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    kind = order.args["project"]
    _add_project(
        state,
        order,
        _next_project_id(state),
        "cerp",
        kind,
        _CERP_COSTS[kind],
        state.day + 7,
        _CERP_SUPPORT_GAINS[kind],
        0.0,
    )


def _handle_prt_project(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    kind = order.args["kind"]
    weeks = 3 + int(roll(state.seed, state.week, state.day, "prt_delay", district_id) * 2)
    support_gain, economy_gain = _PRT_GAINS[kind]
    _add_project(
        state,
        order,
        _next_project_id(state),
        "prt",
        kind,
        PRT_COSTS[kind],
        state.day + weeks * 7,
        support_gain,
        economy_gain,
    )


def _handle_train_local_forces(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    for due_day, delta in ((state.day + 14, 0.20), (state.day + 21, 0.15)):
        schedule_effect(
            state,
            due_day,
            order.tool,
            "police_gain",
            district_id=district_id,
            payload={"district_id": district_id, "delta": delta},
        )


def _handle_offer_amnesty(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    for due_day in (state.day + 7, state.day + 14):
        schedule_effect(
            state,
            due_day,
            order.tool,
            "amnesty_pulse",
            district_id=district_id,
            payload={"district_id": district_id},
        )


def _handle_information_operation(state: GameState, order: Order) -> None:
    district_id = order.args["district"]
    weeks = 1 + int(roll(state.seed, state.week, state.day, "info_delay", district_id) * 2)
    schedule_effect(
        state,
        state.day + weeks * 7,
        order.tool,
        "support_shift",
        district_id=district_id,
        payload={
            "district_id": district_id,
            "delta": 0.05,
            "requires_no_incident": True,
            "standing": -2,
        },
    )


def _handle_press_embed(state: GameState, order: Order) -> None:
    state.districts[order.args["district"]].press_embed = True


def _handle_brief_legislature(state: GameState, order: Order) -> None:
    reduced = (
        state.standing < BRIEF_LEGISLATURE_LOW_STANDING
        or state.stats.friendly_deaths > BRIEF_LEGISLATURE_FRIENDLY_DEATHS
    )
    gain = BRIEF_LEGISLATURE_LOW_PC if reduced else BRIEF_LEGISLATURE_BASE_PC
    state.political_capital = min(100.0, state.political_capital + gain)
    state.legislature_briefed_weeks.append(state.week)


def _handle_request_surge(state: GameState, order: Order) -> None:
    weeks = 1 + int(roll(state.seed, state.week, state.day, "surge_delay", "surge") * 2)
    schedule_effect(
        state,
        state.day + weeks * 7,
        order.tool,
        "surge_approval",
        payload={"companies": order.args["companies"]},
    )


def _handle_court_donors(state: GameState, order: Order) -> None:
    weeks = 2 + int(roll(state.seed, state.week, state.day, "donor_delay", "donors") * 2)
    schedule_effect(
        state,
        state.day + weeks * 7,
        order.tool,
        "donor_package",
    )


def _handle_pressure_neighbor(state: GameState, order: Order) -> None:
    weeks = 2 + int(roll(state.seed, state.week, state.day, "neighbor_delay", "neighbor") * 3)
    schedule_effect(
        state,
        state.day + weeks * 7,
        order.tool,
        "neighbor_pressure",
    )


def _handle_invite_observers(state: GameState, order: Order) -> None:
    state.observers_start_day = state.day + 7
    state.observers_until_day = state.day + 28
    add_echo(state, "Observers arrive next week for 3 weeks.")


HANDLERS: dict[str, Callable[[GameState, Order], None]] = {
    "deploy_patrol": _handle_deploy_patrol,
    "assign_isr": _handle_assign_isr,
    "build_checkpoint": _handle_build_checkpoint,
    "harsh_interrogation": _handle_harsh_interrogation,
    "night_raid": _handle_night_raid,
    "target_leader": _handle_target_leader,
    "air_strike": _handle_air_strike,
    "cordon_and_search": _handle_cordon_and_search,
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


def resolve_order_day(state: GameState, order: Order, day: int) -> None:
    if order.tool not in RESOLUTION_DAY:
        return
    day_of_week = (day - 1) % 7 + 1
    if RESOLUTION_DAY[order.tool] != day_of_week:
        return
    HANDLERS[order.tool](state, order)
