from typing import Callable

from .config import COMMS_TIERS, TOTAL_DAYS, TRIBAL_PAYMENT_COST
from .insurgent import pressure
from .models import Cell, Company, GameState, ScheduledEffect
from .rng import check, roll
from .scenarios import neighbors
from .state_ops import add_echo, change_standing, recompute_standing, schedule_effect

HANDLERS: dict[str, Callable[[GameState, ScheduledEffect], None]] = {}


def _handler(kind: str):
    def decorate(function):
        HANDLERS[kind] = function
        return function

    return decorate


def _district_for(state: GameState, effect: ScheduledEffect):
    district_id = effect.district_id or effect.payload.get("district_id")
    if district_id is None:
        return None
    return state.districts[district_id]


def _next_cell_id(state: GameState) -> str:
    highest = 0
    for cell_id in state.cells:
        if cell_id.startswith("C") and cell_id[1:].isdigit():
            highest = max(highest, int(cell_id[1:]))
    return f"C{highest + 1:02d}"


def _create_cell(state: GameState, district_id: str, network_id: str, strength: int) -> Cell:
    if network_id not in state.networks:
        network_id = next(iter(sorted(state.networks))) if state.networks else "N3"
    network = state.networks[network_id]
    cell = Cell(
        id=_next_cell_id(state),
        network_id=network_id,
        district_id=district_id,
        strength=strength,
        funding=network.funding,
        leader_quality=0.5,
        safe_houses=1,
        activity=0.6,
        morale=0.6,
        mode="active",
    )
    state.cells[cell.id] = cell
    return cell


def _non_dark_cells(state: GameState, district_id: str) -> list[Cell]:
    return sorted(
        (
            cell
            for cell in state.cells.values()
            if cell.district_id == district_id and cell.mode != "dark"
        ),
        key=lambda c: c.id,
    )


def _infer_network(state: GameState, district_id: str) -> str:
    cells = sorted(
        (cell for cell in state.cells.values() if cell.district_id == district_id),
        key=lambda c: c.id,
    )
    if cells:
        return cells[0].network_id
    if "N3" in state.networks:
        return "N3"
    return sorted(state.networks)[0]


def _add_fighters(
    state: GameState,
    district_id: str,
    count: int,
    create_network_id: str | None = None,
) -> None:
    existing = _non_dark_cells(state, district_id)
    if existing:
        existing[0].strength += count
        return
    network_id = create_network_id or _infer_network(state, district_id)
    _create_cell(state, district_id, network_id, count)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@_handler("tribal_flip")
def _tribal_flip(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None or district.tribal_deal != "negotiating":
        return
    due_day = effect.due_day + 14
    affected = [district]
    for neighbor_id in neighbors(state, district.id):
        neighbor = state.districts[neighbor_id]
        if neighbor.majority_group == district.majority_group:
            neighbor.intel = min(1.0, neighbor.intel + 0.10)
            if neighbor.tribal_deal == "none":
                neighbor.tribal_deal = "active"
                neighbor.tribal_deal_next_payment_day = due_day
                affected.append(neighbor)
    district.intel = min(1.0, district.intel + 0.10)
    for target in affected:
        target.tribal_deal = "active"
        target.police = min(1.0, target.police + 0.10)
        target.tribal_deal_next_payment_day = due_day
        schedule_effect(
            state,
            due_day,
            effect.source,
            "tribal_payment",
            district_id=target.id,
            payload={"district_id": target.id},
        )
    add_echo(state, f"Tribal deal in {district.id}: the group is now active.")


@_handler("tribal_payment")
def _tribal_payment(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None or district.tribal_deal != "active":
        return
    if state.budget >= TRIBAL_PAYMENT_COST:
        state.budget -= TRIBAL_PAYMENT_COST
        district.tribal_missed_payments = 0
        due_day = effect.due_day + 14
        district.tribal_deal_next_payment_day = due_day
        schedule_effect(
            state,
            due_day,
            effect.source,
            "tribal_payment",
            district_id=district.id,
            payload={"district_id": district.id},
        )
        add_echo(
            state,
            f"Tribal payment: ${TRIBAL_PAYMENT_COST:,} paid in {district.id}.",
        )
    else:
        district.tribal_missed_payments += 1
        add_echo(state, f"Tribal payment in {district.id} was missed.")
        if district.tribal_missed_payments >= 2:
            district.tribal_deal = "lapsed"
            district.tribal_deal_next_payment_day = 0
            _add_fighters(state, district.id, 8, create_network_id="N3")
            add_echo(state, f"Tribal deal in {district.id}: the deal has lapsed.")
        else:
            due_day = effect.due_day + 14
            district.tribal_deal_next_payment_day = due_day
            schedule_effect(
                state,
                due_day,
                effect.source,
                "tribal_payment",
                district_id=district.id,
                payload={"district_id": district.id},
            )


@_handler("support_shift")
def _support_shift(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    delta = effect.payload.get("delta", 0.0)
    if effect.payload.get("requires_no_incident") and district.incident_week >= state.week - 1:
        district.support = _clamp(district.support - delta, 0.0, 1.0)
        standing_penalty = abs(effect.payload.get("standing", 0))
        change_standing(state, -standing_penalty)
        add_echo(
            state,
            f"Information operation in {district.id} reversed: a later incident contradicted the message.",
        )
    else:
        district.support = _clamp(district.support + delta, 0.0, 1.0)
        if effect.source == "cordon_and_search":
            add_echo(
                state,
                f"Cordon and search in {district.id}: public support fell after friction.",
            )
        else:
            add_echo(
                state,
                f"Information operation in {district.id}: public support shifted.",
            )


@_handler("build_complete")
def _build_complete(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    kind = effect.payload.get("kind")
    if kind == "checkpoint":
        district.checkpoint = True
    elif kind == "wall":
        district.wall = True
    schedule_effect(
        state,
        effect.due_day + 14,
        effect.source,
        "structure_friction",
        district_id=district.id,
        payload={"district_id": district.id, "kind": kind},
    )
    add_echo(state, f"Construction in {district.id}: the {kind} is complete.")


@_handler("structure_friction")
def _structure_friction(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    kind = effect.payload.get("kind")
    support_loss = 0.07 if kind == "wall" else 0.05
    economy_loss = 5 if kind == "wall" else 3
    district.support = max(0.0, district.support - support_loss)
    district.economy = max(0.0, district.economy - economy_loss)
    add_echo(state, f"Structure friction in {district.id}: the {kind} reduces support and trade.")


@_handler("scandal_check")
def _scandal_check(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    if check(state, "scandal", district.id, state.coeffs.scandal_chance):
        change_standing(state, -8.0)
        district.support = max(0.0, district.support - 0.08)
        district.grievance = min(1.0, district.grievance + 0.10)
        schedule_effect(
            state,
            effect.due_day + 14,
            effect.source,
            "radicalization",
            district_id=district.id,
            payload={"district_id": district.id, "n": 6},
        )
        add_echo(state, f"Scandal in {district.id}: harsh interrogation methods are exposed.")


@_handler("radicalization")
def _radicalization(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    n = int(effect.payload.get("n", 0))
    _add_fighters(state, district.id, n)
    add_echo(state, f"Scandal fallout in {district.id}: new fighters join the insurgency.")


@_handler("backlash")
def _backlash(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    district.support = max(0.0, district.support - 0.05)
    district.grievance = min(1.0, district.grievance + 0.08)
    _add_fighters(state, district.id, 4)
    add_echo(state, f"Backlash in {district.id}: local anger grows after civilian harm.")


@_handler("investigation")
def _investigation(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    change_standing(state, -6.0)
    if district is not None and effect.payload.get("civilian_deaths", 0) > 0:
        district.support = max(0.0, district.support - 0.05)
    place = district.id if district is not None else "the province"
    add_echo(state, f"Investigation in {place}: the air strike draws official review.")


@_handler("commander_successor")
def _commander_successor(state: GameState, effect: ScheduledEffect) -> None:
    network_id = effect.payload.get("network_id")
    if network_id is None:
        network = next(
            (n for n in state.networks.values() if n.commander_down_until_day == effect.due_day),
            None,
        )
    else:
        network = state.networks[network_id]
    if network is None:
        return
    current_index = COMMS_TIERS.index(network.comms_tier)
    previous_tier = effect.payload.get("previous_tier", network.comms_tier)
    previous_index = COMMS_TIERS.index(previous_tier)
    network.comms_tier = COMMS_TIERS[min(previous_index, current_index + 1)]
    network.commander_quality = min(1.0, network.commander_quality + 0.10)
    network.commander_down_until_day = 0
    add_echo(state, f"Leadership change: network {network.id} has a new commander.")


@_handler("project_complete")
def _project_complete(state: GameState, effect: ScheduledEffect) -> None:
    project_id = effect.payload.get("project_id")
    project = next((p for p in state.projects if p.id == project_id), None)
    if project is None or project.status != "building":
        return
    district = state.districts[project.district_id]
    if project.source == "prt":
        chance = state.coeffs.sabotage_base + state.coeffs.sabotage_police * (1 - district.police)
        if check(state, "project.sabotage", project.id, chance):
            project.status = "destroyed"
            add_echo(state, f"Project in {district.id}: the {project.kind} was sabotaged.")
            return
    project.status = "complete"
    support_gain = float(effect.payload.get("support_gain", 0.0))
    economy_gain = float(effect.payload.get("economy_gain", 0.0))
    district.support = _clamp(district.support + support_gain, 0.0, 1.0)
    district.economy = _clamp(district.economy + economy_gain, 0.0, 100.0)
    add_echo(state, f"Project in {district.id}: the {project.kind} is complete.")


@_handler("police_gain")
def _police_gain(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    gain = float(effect.payload.get("delta", 0.0))
    if state.stats.aid_spent > 700_000:
        gain *= 0.5
    district.police = min(1.0, district.police + gain)
    add_echo(state, f"Local forces in {district.id}: police capacity rose.")


@_handler("amnesty_pulse")
def _amnesty_pulse(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    total = 0
    for cell in _non_dark_cells(state, district.id):
        leaving = int(cell.strength * state.coeffs.amnesty_share * district.support)
        if leaving > 0:
            cell.strength = max(0, cell.strength - leaving)
            total += leaving
    state.stats.fighters_demobilized += total
    if total > 0:
        add_echo(state, f"Amnesty program in {district.id}: {total} fighters left their cells.")


@_handler("surge_approval")
def _surge_approval(state: GameState, effect: ScheduledEffect) -> None:
    companies = int(effect.payload.get("companies", 0))
    if state.standing >= 50 and not state.review_failed:
        delay = 21 + 7 * int(roll(state.seed, state.week, state.day, "surge_arrival_delay", "surge") * 2)
        schedule_effect(
            state,
            effect.due_day + delay,
            effect.source,
            "surge_arrival",
            payload={"companies": companies},
        )
        add_echo(state, "Surge request approved: additional companies are on the way.")
    else:
        add_echo(state, "Surge request rejected.")


@_handler("surge_arrival")
def _surge_arrival(state: GameState, effect: ScheduledEffect) -> None:
    companies = int(effect.payload.get("companies", 0))
    used = {int(c.id) for c in state.companies if c.id.isdigit()}
    next_id = 1
    for _ in range(companies):
        while next_id in used:
            next_id += 1
        state.companies.append(Company(id=str(next_id), busy_until_day=0))
        used.add(next_id)
        next_id += 1
    state.surge_companies_arrived += companies
    add_echo(state, f"Surge arrival: {companies} additional companies reached the province.")


@_handler("donor_package")
def _donor_package(state: GameState, effect: ScheduledEffect) -> None:
    if state.standing >= 50:
        state.budget += 200_000
        add_echo(state, "Donor outreach: an aid package of $200,000 arrived.")
    else:
        change_standing(state, -3.0, actor="donors")
        add_echo(state, "Donor outreach: the aid package failed.")


@_handler("neighbor_pressure")
def _neighbor_pressure(state: GameState, effect: ScheduledEffect) -> None:
    if state.standing >= 40:
        for network in state.networks.values():
            network.funding = max(0.0, network.funding - 0.15)
            network.sanctuary = max(0.0, network.sanctuary - 0.15)
        state.attitudes["neighbor"] = max(0.0, state.attitudes.get("neighbor", 50.0) - 10.0)
        recompute_standing(state)
        state.pressure_neighbor_succeeded = True
        add_echo(state, "Neighbor pressure: foreign funding and sanctuary fell.")
    else:
        add_echo(state, "Neighbor pressure: the diplomatic effort failed.")
    retaliation = roll(state.seed, state.week, state.day, "neighbor_retaliation", "neighbor")
    if retaliation <= 0.2:
        state.foreign_funding_boost_until_day = effect.due_day + 14
        add_echo(state, "Neighbor pressure: the neighboring state retaliated with new funding.")


@_handler("cordon_displace")
def _cordon_displace(state: GameState, effect: ScheduledEffect) -> None:
    cell_id = effect.payload.get("cell_id")
    cell = state.cells.get(cell_id)
    if cell is None:
        return
    district_id = effect.payload.get("district_id") or effect.district_id
    if district_id is None:
        return
    options = [(nid, pressure(state, nid)) for nid in neighbors(state, district_id)]
    if not options:
        return
    target_id, _ = min(options, key=lambda pair: (pair[1], pair[0]))
    cell.district_id = target_id
    cell.last_moved_week = state.week


@_handler("cordon_hold_check")
def _cordon_hold_check(state: GameState, effect: ScheduledEffect) -> None:
    district = _district_for(state, effect)
    if district is None:
        return
    patrols = state.last_patrols.get(district.id)
    has_patrol = bool(patrols) and sum(patrols.values()) > 0
    if district.police < 0.4 and not has_patrol:
        network_id = effect.payload.get("network_id", _infer_network(state, district.id))
        _create_cell(state, district.id, network_id, 8)
        add_echo(state, f"Cordon and search: cells returned to {district.id}.")


@_handler("fixed_donor_conference")
def _fixed_donor_conference(state: GameState, effect: ScheduledEffect) -> None:
    early = any(1 <= week <= 5 for week in state.court_donors_weeks)
    threshold = 40 if early else 50
    if state.standing >= threshold:
        package = 250_000 if early else 150_000
        state.budget += package
        add_echo(state, f"Donor conference: an aid package of ${package:,} arrived.")
    else:
        change_standing(state, -5.0, actor="donors")
        add_echo(state, "Donor conference: no aid package was agreed.")


@_handler("fixed_budget_review")
def _fixed_budget_review(state: GameState, effect: ScheduledEffect) -> None:
    briefed = any(5 <= week <= 7 for week in state.legislature_briefed_weeks)
    passed = (
        state.standing >= 40
        and state.stats.friendly_deaths <= 15
        and briefed
    )
    if passed:
        state.budget += 100_000
        state.political_capital = min(100.0, state.political_capital + 10)
        add_echo(state, "Legislative budget review passed: funds and political capital rose.")
    else:
        state.budget = int(state.budget * 0.75)
        state.review_failed = True
        add_echo(state, "Legislative budget review failed: the aid budget was cut.")


@_handler("fixed_neighbor_provocation")
def _fixed_neighbor_provocation(state: GameState, effect: ScheduledEffect) -> None:
    mitigated = state.pressure_neighbor_succeeded or state.standing >= 60
    if not mitigated:
        state.attitudes["neighbor"] = max(0.0, state.attitudes.get("neighbor", 50.0) - 10.0)
        recompute_standing(state)
        state.foreign_funding_boost_multiplier = state.coeffs.recruit_boost
    else:
        state.foreign_funding_boost_multiplier = 1.0 + (
            state.coeffs.recruit_boost - 1.0
        ) / 2.0
    state.foreign_funding_boost_until_day = effect.due_day + 14
    if mitigated:
        add_echo(state, "Neighbor provocation: the response was restrained.")
    else:
        add_echo(state, "Neighbor provocation: the neighboring state funds insurgents.")


def fire_due_effects(state: GameState, day: int) -> None:
    for effect in list(state.scheduled):
        if effect.status != "pending":
            continue
        if effect.due_day > TOTAL_DAYS:
            continue
        if effect.due_day <= day:
            effect.status = "fired"
            HANDLERS[effect.kind](state, effect)
