from typing import Callable

from .config import COMMS_TIERS
from .models import GameState, Order
from .rng import check, roll
from .state_ops import (
    add_civilian_deaths,
    add_grudge,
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
    add_grudge(state, cell.network_id, district_id, order.tool)
    cell.last_hit_week = state.week
    district.intel = min(1.0, district.intel + coeffs.raid_intel_gain)
    if intel < 0.5:
        civilian_chance = coeffs.raid_civilian_base - intel
        if check(state, "raid.civilians", cell.id, civilian_chance):
            n = 1 + int(roll(state.seed, state.week, state.day, "raid.civilian_count", cell.id) * 3)
            add_civilian_deaths(state, district_id, n)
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
    civilian_deaths = 0
    civilian_chance = max(0.0, coeffs.air_strike_civilian_base - coeffs.air_strike_civilian_intel * intel)
    if check(state, "strike.civilians", cell.id, civilian_chance):
        civilian_deaths = 3 + int(
            roll(state.seed, state.week, state.day, "strike.civilian_count", cell.id) * 6
        )
        add_civilian_deaths(state, district_id, civilian_deaths)
    state.standing = max(0.0, state.standing - coeffs.air_strike_standing_drop)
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
        return
    cells = [
        cell
        for cell in sorted(state.cells.values(), key=lambda c: c.id)
        if cell.district_id == district_id
    ]
    networks = set()
    for cell in cells:
        loss = min(
            cell.strength,
            max(1, int(cell.strength * state.coeffs.cordon_hit_fraction)),
        )
        killed, captured = _split_loss(state, loss, "cordon.capture", cell.id)
        cell.strength = max(0, cell.strength - loss)
        state.stats.fighters_killed += killed
        state.stats.fighters_captured += captured
        _record_detainees(state, district_id, captured)
        if cell.network_id not in networks:
            add_grudge(state, cell.network_id, district_id, order.tool)
            networks.add(cell.network_id)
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


HANDLERS: dict[str, Callable[[GameState, Order], None]] = {
    "deploy_patrol": _handle_deploy_patrol,
    "assign_isr": _handle_assign_isr,
    "build_checkpoint": _handle_build_checkpoint,
    "harsh_interrogation": _handle_harsh_interrogation,
    "night_raid": _handle_night_raid,
    "target_leader": _handle_target_leader,
    "air_strike": _handle_air_strike,
    "cordon_and_search": _handle_cordon_and_search,
}


def resolve_order_day(state: GameState, order: Order, day: int) -> None:
    if order.tool not in RESOLUTION_DAY:
        return
    day_of_week = (day - 1) % 7 + 1
    if RESOLUTION_DAY[order.tool] != day_of_week:
        return
    HANDLERS[order.tool](state, order)
