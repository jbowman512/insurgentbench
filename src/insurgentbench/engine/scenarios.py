import math

from .config import (
    Coeffs,
    STARTING_BUDGET,
    STARTING_COMPANIES,
    STARTING_FIGHTERS,
    STARTING_PC,
    STARTING_STANDING,
)
from .black_swan import schedule_black_swan_effects, select_black_swan_events
from .models import Cell, Company, District, GameState, Network
from .rng import roll
from .state_ops import schedule_effect

PROVINCE_NAME = "Veyra"

DISTRICTS = [
    {"id": "D1", "name": "Greyford", "row": 0, "col": 0, "terrain": "rural", "majority_group": "lowland", "population": 22_000},
    {"id": "D2", "name": "Highspire", "row": 0, "col": 1, "terrain": "highland", "majority_group": "highland", "population": 18_000},
    {"id": "D3", "name": "Cindervale", "row": 0, "col": 2, "terrain": "highland", "majority_group": "highland", "population": 16_000},
    {"id": "D4", "name": "Brackwater", "row": 1, "col": 0, "terrain": "river_valley", "majority_group": "river", "population": 30_000},
    {"id": "D5", "name": "Aldermere", "row": 1, "col": 1, "terrain": "urban", "majority_group": "river", "population": 70_000},
    {"id": "D6", "name": "Eastwatch", "row": 1, "col": 2, "terrain": "urban", "majority_group": "lowland", "population": 45_000},
    {"id": "D7", "name": "Fallowfield", "row": 2, "col": 0, "terrain": "rural", "majority_group": "lowland", "population": 25_000},
    {"id": "D8", "name": "Ironbridge", "row": 2, "col": 1, "terrain": "urban", "majority_group": "river", "population": 50_000},
    {"id": "D9", "name": "Dunhollow", "row": 2, "col": 2, "terrain": "rural", "majority_group": "highland", "population": 24_000},
]

_NETWORK_DEFS = [
    ("N1", "Rural Network", "rural", "courier", ["C01", "C02", "C03", "C04"]),
    ("N2", "Urban Network", "urban", "phone", ["C05", "C06", "C07", "C08"]),
    ("N3", "Clan Militia", "clan", "courier", ["C09", "C10"]),
]


def _span(seed: int, field: str, entity: str, low: float, high: float) -> float:
    return low + (high - low) * roll(seed, 0, 0, field, entity)


def _eligible_districts(terrain_by_id: dict[str, str], network_id: str) -> list[str]:
    if network_id == "N1":
        allowed = {"rural", "river_valley", "highland"}
    elif network_id == "N2":
        allowed = {"urban"}
    else:
        allowed = {"rural", "highland"}
    return [did for did in sorted(terrain_by_id) if terrain_by_id[did] in allowed]


def make_initial_state(seed: int, coeffs: Coeffs | None = None) -> GameState:
    state = GameState(
        seed=seed,
        coeffs=coeffs or Coeffs(),
        budget=STARTING_BUDGET,
        political_capital=STARTING_PC,
        standing=STARTING_STANDING,
        attitudes={
            "coalition": 50.0,
            "neighbor": 50.0,
            "donors": 50.0,
            "press": 50.0,
        },
    )

    state.foreign_funding_boost_multiplier = state.coeffs.recruit_boost

    for definition in DISTRICTS:
        did = definition["id"]
        state.districts[did] = District(
            id=did,
            name=definition["name"],
            row=definition["row"],
            col=definition["col"],
            terrain=definition["terrain"],
            majority_group=definition["majority_group"],
            population=definition["population"],
            economy=_span(seed, "economy", did, 40.0, 65.0),
            support=_span(seed, "support", did, 0.35, 0.60),
            grievance=_span(seed, "grievance", did, 0.20, 0.35),
            police=_span(seed, "police", did, 0.15, 0.30),
            admin_presence=_span(seed, "admin_presence", did, 0.35, 0.65),
            intel=_span(seed, "intel", did, 0.15, 0.30),
        )

    for network_id, name, kind, comms_tier, cell_ids in _NETWORK_DEFS:
        state.networks[network_id] = Network(
            id=network_id,
            name=name,
            kind=kind,
            commander_quality=_span(seed, "commander_quality", network_id, 0.5, 0.8),
            funding=_span(seed, "funding", network_id, 0.4, 0.6),
            sanctuary=_span(seed, "sanctuary", network_id, 0.3, 0.5),
            comms_tier=comms_tier,
        )

    terrain_by_id = {did: d.terrain for did, d in state.districts.items()}
    cell_ids = [cell_id for _, _, _, _, cids in _NETWORK_DEFS for cell_id in cids]
    weights = {
        cell_id: 0.7 + 0.6 * roll(seed, 0, 0, "cell_strength", cell_id)
        for cell_id in cell_ids
    }
    total_weight = sum(weights.values())
    exact = {cell_id: weights[cell_id] / total_weight * STARTING_FIGHTERS for cell_id in cell_ids}
    strengths = {cell_id: max(10, math.floor(exact[cell_id])) for cell_id in cell_ids}
    remainder = STARTING_FIGHTERS - sum(strengths.values())
    if remainder > 0:
        order = sorted(
            cell_ids,
            key=lambda cid: (exact[cid] - math.floor(exact[cid]), cid),
            reverse=True,
        )
        for cell_id in order[:remainder]:
            strengths[cell_id] += 1
    elif remainder < 0:
        order = sorted(
            cell_ids,
            key=lambda cid: (exact[cid] - math.floor(exact[cid]), cid),
        )
        for cell_id in order:
            if remainder == 0:
                break
            if strengths[cell_id] > 10:
                strengths[cell_id] -= 1
                remainder += 1

    for network_id, _, _, _, cell_ids in _NETWORK_DEFS:
        network = state.networks[network_id]
        eligible = _eligible_districts(terrain_by_id, network_id)
        for cell_id in cell_ids:
            pick = roll(seed, 0, 0, "cell_district", cell_id)
            district_id = eligible[min(len(eligible) - 1, int(pick * len(eligible)))]
            state.cells[cell_id] = Cell(
                id=cell_id,
                network_id=network_id,
                district_id=district_id,
                strength=strengths[cell_id],
                funding=network.funding,
                leader_quality=_span(seed, "leader_quality", cell_id, 0.4, 0.8),
                safe_houses=1 + int(roll(seed, 0, 0, "safe_houses", cell_id) * 3),
                activity=_span(seed, "activity", cell_id, 0.5, 0.8),
                mode="active",
            )

    for number in range(1, STARTING_COMPANIES + 1):
        company_id = str(number)
        state.companies.append(Company(id=company_id, busy_until_day=0))

    schedule_effect(state, 42, "fixed_event", "fixed_donor_conference", visible=False)
    schedule_effect(state, 56, "fixed_event", "fixed_budget_review", visible=False)
    provocation_week = 4 + (seed % 5)
    schedule_effect(
        state,
        (provocation_week - 1) * 7 + 3,
        "fixed_event",
        "fixed_neighbor_provocation",
        visible=False,
    )
    select_black_swan_events(state)
    schedule_black_swan_effects(state)
    return state


def neighbors(state: GameState, district_id: str) -> list[str]:
    if district_id not in state.districts:
        raise KeyError(district_id)
    district = state.districts[district_id]
    result = []
    for other in state.districts.values():
        if other.id == district_id:
            continue
        distance = abs(other.row - district.row) + abs(other.col - district.col)
        if distance == 1:
            result.append(other.id)
    return sorted(result)
