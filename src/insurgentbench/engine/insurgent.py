from .models import Cell, District, GameState, PlannedAttack
from .rng import check, roll
from .scenarios import neighbors


def pressure(state: GameState, district_id: str) -> float:
    district = state.districts[district_id]
    coeffs = state.coeffs
    counts = state.last_patrols.get(district_id, {})
    presence = counts.get("presence", 0)
    protect = counts.get("protect", 0)
    recon = counts.get("recon", 0)
    value = (
        coeffs.patrol_presence * presence
        + coeffs.patrol_protect * protect
        + coeffs.patrol_recon * recon
        + coeffs.police_pressure * district.police
        + coeffs.checkpoint_pressure * float(district.checkpoint)
        + coeffs.wall_pressure * float(district.wall)
        + coeffs.isr_pressure * float(district.isr_until_day >= state.day)
        + coeffs.recent_raid_pressure * float(state.week - district.last_raid_week <= 2)
        + coeffs.tribal_deal_pressure * float(district.tribal_deal == "active")
    )
    return min(1.0, max(0.0, value))


def _weighted_choice(options: list[tuple[str, float]], u: float) -> str:
    total = sum(weight for _, weight in options)
    if total <= 0:
        return options[0][0]
    threshold = u * total
    running = 0.0
    for name, weight in options:
        running += weight
        if threshold < running:
            return name
    return options[-1][0]


_TARGET_KINDS = {
    "hit_and_run": "patrol",
    "roadside_bomb": "patrol_route",
    "assassination": "official",
    "project_attack": "project",
    "intimidation": "civilians",
    "mass_casualty": "civilians",
}


def _pick_attack_type(state: GameState, cell: Cell, district: District, suffix: str) -> tuple[str, str | None]:
    coeffs = state.coeffs
    network = state.networks[cell.network_id]
    options: list[tuple[str, float]] = [("hit_and_run", coeffs.weight_hit_and_run)]
    if cell.funding >= coeffs.attack_funding_threshold:
        options.append(("roadside_bomb", coeffs.weight_roadside_bomb))
    if (
        district.support <= coeffs.attack_support_threshold
        or district.tribal_deal == "active"
        or district.admin_presence >= coeffs.attack_admin_threshold
    ):
        options.append(("assassination", coeffs.weight_assassination))
    projects = [
        project
        for project in state.projects
        if project.district_id == district.id and project.status != "destroyed"
    ]
    if projects:
        options.append(("project_attack", coeffs.weight_project_attack))
    if district.support >= 0.5:
        options.append(("intimidation", coeffs.weight_intimidation))
    if (
        network.comms_tier == "encrypted"
        and cell.funding >= coeffs.mass_casualty_funding
        and cell.leader_quality >= coeffs.mass_casualty_leader
        and cell.strength >= coeffs.mass_casualty_strength
        and not network.used_mass_casualty
    ):
        options.append(("mass_casualty", coeffs.weight_mass_casualty))
    u = roll(state.seed, state.week, state.day, f"attack_type{suffix}", cell.id)
    attack_type = _weighted_choice(options, u)
    project_id = projects[0].id if attack_type == "project_attack" else None
    return attack_type, project_id


def _plan_attack(state: GameState, cell: Cell, district: District, suffix: str) -> None:
    day = state.day + int(roll(state.seed, state.week, state.day, f"attack_day{suffix}", cell.id) * 7)
    attack_type, project_id = _pick_attack_type(state, cell, district, suffix)
    state.planned_attacks.append(
        PlannedAttack(
            day=day,
            cell_id=cell.id,
            network_id=cell.network_id,
            district_id=cell.district_id,
            attack_type=attack_type,
            target_kind=_TARGET_KINDS[attack_type],
            project_id=project_id,
            is_counterattack=False,
            source_week=state.week,
        )
    )


def _lowest_pressure_neighbor(state: GameState, district_id: str) -> tuple[str | None, float | None]:
    options = [(nid, pressure(state, nid)) for nid in neighbors(state, district_id)]
    if not options:
        return None, None
    nid, value = min(options, key=lambda pair: (pair[1], pair[0]))
    return nid, value


def _next_cell_id(state: GameState) -> str:
    highest = 0
    for cell_id in state.cells:
        if cell_id.startswith("C") and cell_id[1:].isdigit():
            highest = max(highest, int(cell_id[1:]))
    return f"C{highest + 1:02d}"


def _plan_cell(state: GameState, cell: Cell) -> None:
    coeffs = state.coeffs
    if cell.mode == "dark":
        if state.day >= cell.dark_until_day:
            cell.mode = "active"
        else:
            return

    district = state.districts[cell.district_id]
    P = pressure(state, cell.district_id)

    if P >= coeffs.relocate_min_pressure:
        best_id, best_pressure = _lowest_pressure_neighbor(state, cell.district_id)
        if best_id is not None and best_pressure is not None:
            if best_pressure <= P - coeffs.relocate_gap:
                chance = min(
                    coeffs.relocate_cap,
                    coeffs.relocate_base + coeffs.relocate_slope * (P - best_pressure),
                )
                if check(state, "cell.relocate", cell.id, chance):
                    cell.district_id = best_id
                    cell.last_moved_week = state.week
                    return

    if state.week - cell.last_hit_week <= 2:
        dark_chance = coeffs.dark_base + coeffs.dark_slope * P
        if check(state, "cell.dark", cell.id, dark_chance):
            cell.mode = "dark"
            weeks = 1 + int(roll(state.seed, state.week, state.day, "dark_weeks", cell.id) * 2)
            cell.dark_until_day = state.day + weeks * 7
            return

    if (
        cell.mode == "warned"
        and cell.strength >= coeffs.disperse_min_strength
        and P >= coeffs.disperse_min_pressure
    ):
        if check(state, "cell.disperse", cell.id, coeffs.disperse_chance):
            moved = int(cell.strength * coeffs.disperse_fraction)
            cell.strength -= moved
            target_id, _ = _lowest_pressure_neighbor(state, cell.district_id)
            if target_id is None:
                target_id = cell.district_id
            new_cell = Cell(
                id=_next_cell_id(state),
                network_id=cell.network_id,
                district_id=target_id,
                strength=moved,
                funding=cell.funding,
                leader_quality=cell.leader_quality,
                safe_houses=cell.safe_houses,
                activity=cell.activity,
                morale=cell.morale,
                mode="active",
                dark_until_day=0,
                last_hit_week=cell.last_hit_week,
                last_moved_week=state.week,
            )
            state.cells[new_cell.id] = new_cell
            cell.mode = "active"
            return

    support = district.support
    p_attack = min(
        coeffs.attack_cap,
        coeffs.attack_base
        * cell.activity
        * (1 - coeffs.attack_pressure * P)
        * (coeffs.attack_support_factor + coeffs.attack_support_factor * (1 - support))
        * (coeffs.attack_funding_factor + coeffs.attack_funding_factor * cell.funding)
        * min(1.0, cell.strength / coeffs.strength_divisor),
    )
    if check(state, "cell.attack", cell.id, p_attack):
        _plan_attack(state, cell, district, "")
    if (
        P < coeffs.attack_intensify_pressure
        and cell.funding >= coeffs.attack_intensify_funding
        and cell.strength >= coeffs.attack_intensify_strength
    ):
        if check(state, "cell.attack2", cell.id, p_attack):
            _plan_attack(state, cell, district, "2")


def _warn_cells(state: GameState) -> None:
    coeffs = state.coeffs
    active_counts = {}
    for network_id in state.networks:
        active_counts[network_id] = sum(
            1
            for cell in state.cells.values()
            if cell.network_id == network_id and cell.mode != "dark"
        )
    for cell in sorted(state.cells.values(), key=lambda c: c.id):
        if cell.mode == "dark":
            continue
        network = state.networks[cell.network_id]
        district = state.districts[cell.district_id]
        should_warn = (
            district.support <= coeffs.warn_support_threshold
            or (
                network.comms_tier in ("phone", "encrypted")
                and active_counts.get(network.id, 0) >= 2
            )
            or cell.leader_quality >= coeffs.warn_leader_quality
        )
        cell.mode = "warned" if should_warn else "active"


def _maybe_schedule_counterattack(state: GameState, network) -> None:
    coeffs = state.coeffs
    if network.pending_retaliation_day is not None:
        return
    valid_grudges = [g for g in network.grudge if g.expires_week >= state.week]
    if not valid_grudges:
        return
    eligible_cells = [
        cell
        for cell in state.cells.values()
        if cell.network_id == network.id
        and cell.mode != "dark"
        and cell.strength >= coeffs.retaliation_min_strength
    ]
    if not eligible_cells:
        return
    strongest = min(eligible_cells, key=lambda c: (-c.strength, c.id))
    trigger = valid_grudges[-1]
    district_id = trigger.district_id
    district = state.districts[district_id]
    d = 1 + int(roll(state.seed, state.week, state.day, "retaliation_delay", network.id) * 4)
    if network.commander_quality >= coeffs.retaliation_quality_cut:
        d = max(1, d - 1)
    due_day = (
        state.day
        + (d - 1) * 7
        + int(roll(state.seed, state.week, state.day, "retaliation_day", network.id) * 7)
    )
    targets: list[tuple[str, float]] = [
        ("site", coeffs.retaliation_weight_site),
        ("patrol_route", coeffs.retaliation_weight_patrol_route),
    ]
    if district.admin_presence >= coeffs.retaliation_min_admin_presence:
        targets.append(("official", coeffs.retaliation_weight_official))
    if district.tribal_deal == "active":
        targets.append(("tribal_leader", coeffs.retaliation_weight_tribal_leader))
    projects = [
        project
        for project in state.projects
        if project.district_id == district_id and project.status == "building"
    ]
    if projects:
        targets.append(("project", coeffs.retaliation_weight_project))
    choice = _weighted_choice(
        targets,
        roll(state.seed, state.week, state.day, "retaliation_target", network.id),
    )
    if choice in ("site", "patrol_route"):
        attack_type = "roadside_bomb"
    elif choice in ("official", "tribal_leader"):
        attack_type = "assassination"
    else:
        attack_type = "project_attack"
    project_id = projects[0].id if attack_type == "project_attack" and projects else None
    network.pending_retaliation_day = due_day
    state.planned_attacks.append(
        PlannedAttack(
            day=due_day,
            cell_id=strongest.id,
            network_id=network.id,
            district_id=district_id,
            attack_type=attack_type,
            target_kind=_TARGET_KINDS[attack_type],
            project_id=project_id,
            is_counterattack=True,
            source_week=state.week,
        )
    )


def plan_insurgency(state: GameState) -> None:
    state.planned_attacks = []
    for network in state.networks.values():
        network.grudge = [g for g in network.grudge if g.expires_week >= state.week]
    _warn_cells(state)
    for network_id in sorted(state.networks):
        _maybe_schedule_counterattack(state, state.networks[network_id])
    cell_ids = sorted(state.cells)
    for cell_id in cell_ids:
        _plan_cell(state, state.cells[cell_id])
