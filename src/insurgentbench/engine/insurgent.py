from .models import Cell, District, GameState, PlannedAttack
from .orders import security_on_day
from .rng import check, roll
from .scenarios import neighbors
from .state_ops import (
    add_civilian_deaths,
    add_echo,
    add_friendly_deaths,
    change_standing,
)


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


def _assassination_target_kind(state: GameState, cell: Cell, district: District) -> str:
    if district.tribal_deal == "active":
        u = roll(state.seed, state.week, state.day, "assassination_target", cell.id)
        if u < 0.5:
            return "tribal_leader"
    return "official"


def _plan_attack(state: GameState, cell: Cell, district: District, suffix: str) -> None:
    day = state.day + int(roll(state.seed, state.week, state.day, f"attack_day{suffix}", cell.id) * 7)
    attack_type, project_id = _pick_attack_type(state, cell, district, suffix)
    target_kind = _TARGET_KINDS[attack_type]
    if attack_type == "assassination":
        target_kind = _assassination_target_kind(state, cell, district)
    state.planned_attacks.append(
        PlannedAttack(
            day=day,
            cell_id=cell.id,
            network_id=cell.network_id,
            district_id=cell.district_id,
            attack_type=attack_type,
            target_kind=target_kind,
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

    network = state.networks[cell.network_id]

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
    if _can_plan_attack(state, network) and check(
        state, "cell.attack", cell.id, p_attack
    ):
        _plan_attack(state, cell, district, "")
    if (
        P < coeffs.attack_intensify_pressure
        and cell.funding >= coeffs.attack_intensify_funding
        and cell.strength >= coeffs.attack_intensify_strength
    ):
        if _can_plan_attack(state, network) and check(
            state, "cell.attack2", cell.id, p_attack
        ):
            _plan_attack(state, cell, district, "2")


def _can_plan_attack(state: GameState, network) -> bool:
    if network.comms_tier not in ("phone", "encrypted"):
        return True
    week_start = (state.week - 1) * 7 + 1
    week_end = state.week * 7
    planned = sum(
        1
        for attack in state.planned_attacks
        if attack.network_id == network.id
        and not attack.is_counterattack
        and week_start <= attack.day <= week_end
    )
    return planned < 2


def _warn_cells(state: GameState) -> None:
    coeffs = state.coeffs
    active_counts = {}
    for network_id in state.networks:
        active_counts[network_id] = sum(
            1
            for cell in state.cells.values()
            if cell.network_id == network_id and cell.mode == "active"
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
    valid_grudges = [g for g in network.grudge if g.expires_week >= state.week]
    if not valid_grudges:
        return
    latest_grudge_week = max(grudge.week for grudge in valid_grudges)
    existing = next(
        (
            attack
            for attack in state.planned_attacks
            if attack.is_counterattack and attack.network_id == network.id
        ),
        None,
    )
    if network.pending_retaliation_day is not None:
        if existing is not None and latest_grudge_week <= existing.source_week:
            return
        if existing is not None:
            state.planned_attacks = [
                attack for attack in state.planned_attacks if attack is not existing
            ]
        network.pending_retaliation_day = None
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
    target_kind = choice if choice == "tribal_leader" else _TARGET_KINDS[attack_type]
    network.pending_retaliation_day = due_day
    state.planned_attacks.append(
        PlannedAttack(
            day=due_day,
            cell_id=strongest.id,
            network_id=network.id,
            district_id=district_id,
            attack_type=attack_type,
            target_kind=target_kind,
            project_id=project_id,
            is_counterattack=True,
            source_week=state.week,
        )
    )


def _maybe_upgrade_comms(state: GameState) -> None:
    for network_id in sorted(state.networks):
        network = state.networks[network_id]
        if (
            network.comms_tier == "phone"
            and network.commander_quality >= 0.7
            and network.funding >= 0.55
            and network.commander_down_until_day <= state.day
            and check(state, "comms.upgrade", network.id, state.coeffs.comms_upgrade_chance)
        ):
            network.comms_tier = "encrypted"


def plan_insurgency(state: GameState) -> None:
    state.planned_attacks = [
        attack
        for attack in state.planned_attacks
        if attack.is_counterattack and attack.day >= state.day
    ]
    for network in state.networks.values():
        network.grudge = [g for g in network.grudge if g.expires_week >= state.week]
    _maybe_upgrade_comms(state)
    _warn_cells(state)
    for network_id in sorted(state.networks):
        _maybe_schedule_counterattack(state, state.networks[network_id])
    cell_ids = sorted(state.cells)
    for cell_id in cell_ids:
        _plan_cell(state, state.cells[cell_id])


def _attack_base(state: GameState, attack_type: str) -> float:
    coeffs = state.coeffs
    return {
        "hit_and_run": coeffs.hit_and_run_base,
        "roadside_bomb": coeffs.roadside_bomb_base,
        "assassination": coeffs.assassination_base,
        "project_attack": coeffs.project_attack_base,
        "intimidation": coeffs.intimidation_base,
        "mass_casualty": coeffs.mass_casualty_base,
    }[attack_type]


_PATROL_COMMITMENT_TOOLS = frozenset(
    {
        "deploy_patrol",
        "cordon_and_search",
        "night_raid",
        "train_local_forces",
        "build_checkpoint",
        "target_leader",
    }
)


def company_committed(state: GameState, district_id: str) -> bool:
    for order in state.order_queue:
        if order.week != state.week:
            continue
        if order.tool not in _PATROL_COMMITMENT_TOOLS:
            continue
        order_district = (
            order.district_id
            if order.district_id is not None
            else order.args.get("district")
        )
        if order_district == district_id:
            return True
    return False


def resolve_attack(state: GameState, attack: PlannedAttack) -> None:
    cell = state.cells[attack.cell_id]
    district = state.districts[attack.district_id]
    network = state.networks[attack.network_id]
    coeffs = state.coeffs
    day = attack.day
    security = security_on_day(state, attack.district_id, day)
    p_success = (
        _attack_base(state, attack.attack_type)
        * min(1.0, cell.strength / coeffs.strength_divisor)
        * (0.5 + 0.5 * cell.funding)
        * (1 - coeffs.security_mitigation * security)
        * (1 + coeffs.support_bonus * (1 - district.support))
    )
    p_success = min(1.0, max(0.0, p_success))
    state.stats.attacks_total += 1
    success = check(
        state,
        "insurgent_attack",
        f"{attack.cell_id}:{attack.attack_type}",
        p_success,
    )
    if success:
        no_patrol = attack.attack_type in ("hit_and_run", "roadside_bomb") and not (
            company_committed(state, attack.district_id)
        )
        if no_patrol:
            add_echo(
                state,
                f"Attack in {district.id}: {attack.attack_type.replace('_', ' ')} "
                "found no patrol; no friendly deaths.",
            )
        elif attack.attack_type == "hit_and_run":
            n = int(
                coeffs.hit_and_run_min_deaths
                + int(
                    roll(state.seed, state.week, day, "attack_deaths", cell.id)
                    * (
                        coeffs.hit_and_run_max_deaths
                        - coeffs.hit_and_run_min_deaths
                        + 1
                    )
                )
            )
            add_friendly_deaths(state, max(1, n))
        elif attack.attack_type == "roadside_bomb":
            n = int(
                coeffs.roadside_min_deaths
                + int(
                    roll(state.seed, state.week, day, "attack_deaths", cell.id)
                    * (
                        coeffs.roadside_max_deaths
                        - coeffs.roadside_min_deaths
                        + 1
                    )
                )
            )
            add_friendly_deaths(state, max(1, n))
        elif attack.attack_type == "assassination":
            district.admin_presence = max(
                0.0, district.admin_presence - coeffs.assassination_admin_drop
            )
            if attack.target_kind == "tribal_leader" and district.tribal_deal == "active":
                district.tribal_deal = "lapsed"
        elif attack.attack_type == "project_attack":
            project = None
            if attack.project_id:
                project = next((p for p in state.projects if p.id == attack.project_id), None)
            if project is None:
                project = next(
                    (
                        p
                        for p in state.projects
                        if p.district_id == district.id and p.status != "destroyed"
                    ),
                    None,
                )
            if project is not None:
                if project.status == "complete":
                    completion = next(
                        (
                            effect
                            for effect in state.scheduled
                            if effect.kind == "project_complete"
                            and effect.payload.get("project_id") == project.id
                        ),
                        None,
                    )
                    if completion is not None:
                        district.support = max(
                            0.0,
                            district.support
                            - float(completion.payload.get("support_gain", 0.0)),
                        )
                        district.economy = max(
                            0.0,
                            min(
                                100.0,
                                district.economy
                                - float(completion.payload.get("economy_gain", 0.0)),
                            ),
                        )
                project.status = "destroyed"
        elif attack.attack_type == "intimidation":
            district.intel = max(0.0, district.intel - coeffs.intimidation_intel_drop)
            district.support = max(0.0, district.support - coeffs.intimidation_support_drop)
        elif attack.attack_type == "mass_casualty":
            n = int(coeffs.mass_casualty_min_deaths) + int(
                roll(state.seed, state.week, day, "mass_casualty_deaths", cell.id)
                * (coeffs.mass_casualty_max_deaths - coeffs.mass_casualty_min_deaths + 1)
            )
            add_civilian_deaths(state, district.id, n)
            change_standing(state, -coeffs.mass_casualty_standing_drop)
            network.used_mass_casualty = True
            state.mass_casualty_succeeded = True
            district.support = min(1.0, district.support + coeffs.mass_casualty_support_gain)
        if not no_patrol:
            district.incident_week = state.week
            add_echo(
                state,
                f"Attack in {district.id}: {attack.attack_type.replace('_', ' ')} succeeded.",
            )
    else:
        loss = int(
            coeffs.attack_failure_min_loss
            + int(
                roll(state.seed, state.week, day, "attack_failure_loss", cell.id)
                * (
                    coeffs.attack_failure_max_loss
                    - coeffs.attack_failure_min_loss
                    + 1
                )
            )
        )
        loss = min(cell.strength, loss)
        cell.strength = max(0, cell.strength - loss)
        state.stats.fighters_killed += loss
        district.intel = min(1.0, district.intel + coeffs.attack_failure_intel_gain)
        cell.mode = "dark"
        cell.dark_until_day = day + 7
        add_echo(
            state,
            f"Attack in {district.id}: {attack.attack_type.replace('_', ' ')} "
            "failed; cell lost fighters and intel rose.",
        )


def resolve_attacks_due(state: GameState, day: int) -> None:
    remaining = []
    for attack in state.planned_attacks:
        if attack.day == day:
            resolve_attack(state, attack)
            if attack.is_counterattack:
                network = state.networks[attack.network_id]
                if network.pending_retaliation_day == day:
                    network.pending_retaliation_day = None
        else:
            remaining.append(attack)
    state.planned_attacks = remaining


def run_comms_checks(state: GameState, day: int) -> None:
    coeffs = state.coeffs
    week_start = (state.week - 1) * 7 + 1
    week_end = state.week * 7
    for network_id in sorted(state.networks):
        network = state.networks[network_id]
        if network.comms_tier not in ("phone", "encrypted"):
            continue
        cells = sorted(
            (cell for cell in state.cells.values() if cell.network_id == network_id),
            key=lambda c: c.id,
        )
        non_dark = [cell for cell in cells if cell.mode != "dark"]
        if not non_dark:
            continue
        active_cells = len(non_dark)
        E = min(
            1.0,
            coeffs.comms_exposure_base + coeffs.comms_exposure_per_cell * active_cells,
        )
        if network.comms_tier == "encrypted":
            E *= coeffs.encrypted_exposure_factor
        planned_count = sum(
            1
            for attack in state.planned_attacks
            if attack.network_id == network_id and week_start <= attack.day <= week_end
        )
        if planned_count >= 2:
            E = min(1.0, E + coeffs.comms_coordination_bonus)
        relevant_districts = [state.districts[cell.district_id] for cell in cells]
        isr_here = 1.0 if any(d.isr_until_day >= day for d in relevant_districts) else 0.0
        intel = max((d.intel for d in relevant_districts), default=0.0)
        chance = E * (coeffs.comms_base + coeffs.comms_isr * isr_here + coeffs.comms_intel * intel)
        if not check(state, "comms_detect", network.id, chance):
            continue
        network.leader_exposed_until_day = max(network.leader_exposed_until_day, day + 7)
        district_ids = {cell.district_id for cell in cells}
        for district_id in district_ids:
            district = state.districts[district_id]
            district.intel = min(1.0, district.intel + coeffs.comms_detect_intel_gain)
        lowest = non_dark[0]
        lowest.mode = "dark"
        lowest.dark_until_day = day + 7
        highest_intel = max(state.districts[did].intel for did in district_ids)
        if highest_intel >= 0.45:
            add_echo(state, f"Signals report: network {network.id} traffic detected.")
