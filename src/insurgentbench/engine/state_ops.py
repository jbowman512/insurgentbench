from .models import Cell, EchoEntry, GameState, Grudge, ScheduledEffect


def next_cell_id(state: GameState) -> str:
    highest = 0
    for cell_id in state.cells:
        if cell_id.startswith("C") and cell_id[1:].isdigit():
            highest = max(highest, int(cell_id[1:]))
    return f"C{highest + 1:02d}"


def create_cell(
    state: GameState, district_id: str, network_id: str, strength: int
) -> Cell:
    if network_id not in state.networks:
        network_id = next(iter(sorted(state.networks))) if state.networks else "N3"
    network = state.networks[network_id]
    cell = Cell(
        id=next_cell_id(state),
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


def non_dark_cells(state: GameState, district_id: str) -> list[Cell]:
    return sorted(
        (
            cell
            for cell in state.cells.values()
            if cell.district_id == district_id and cell.mode != "dark"
        ),
        key=lambda cell: cell.id,
    )


def _infer_network(state: GameState, district_id: str) -> str:
    cells = sorted(
        (cell for cell in state.cells.values() if cell.district_id == district_id),
        key=lambda cell: cell.id,
    )
    if cells:
        return cells[0].network_id
    if "N3" in state.networks:
        return "N3"
    return sorted(state.networks)[0]


def add_fighters(
    state: GameState,
    district_id: str,
    count: int,
    create_network_id: str | None = None,
) -> Cell:
    existing = non_dark_cells(state, district_id)
    if existing:
        existing[0].strength += count
        return existing[0]
    network_id = create_network_id or _infer_network(state, district_id)
    return create_cell(state, district_id, network_id, count)


def schedule_effect(
    state: GameState,
    due_day: int,
    source: str,
    kind: str,
    district_id: str | None = None,
    payload: dict | None = None,
    visible: bool = True,
) -> ScheduledEffect:
    effect = ScheduledEffect(
        due_day=due_day,
        source=source,
        source_week=state.week,
        kind=kind,
        district_id=district_id,
        payload=payload or {},
        visible=visible,
    )
    state.scheduled.append(effect)
    return effect


def add_echo(state: GameState, text: str) -> None:
    state.echo_log.append(EchoEntry(day=state.day, week=state.week, text=text))


def add_grudge(state: GameState, network_id: str, district_id: str, op_type: str) -> None:
    network = state.networks[network_id]
    network.grudge.append(
        Grudge(
            week=state.week,
            district_id=district_id,
            op_type=op_type,
            expires_week=state.week + 4,
        )
    )


def sync_standing(state: GameState) -> None:
    if not state.attitudes:
        return
    average = sum(state.attitudes.values()) / len(state.attitudes)
    drift = state.standing - average
    if abs(drift) > 1e-9:
        for key, value in state.attitudes.items():
            state.attitudes[key] = max(0.0, min(100.0, value + drift))
    state.standing = sum(state.attitudes.values()) / len(state.attitudes)


def recompute_standing(state: GameState) -> None:
    if state.attitudes:
        state.standing = sum(state.attitudes.values()) / len(state.attitudes)


def change_standing(state: GameState, delta: float, actor: str | None = None) -> None:
    if not state.attitudes:
        state.standing = max(0.0, min(100.0, state.standing + delta))
        return
    sync_standing(state)
    if actor in state.attitudes:
        state.attitudes[actor] = max(
            0.0,
            min(100.0, state.attitudes[actor] + delta * len(state.attitudes)),
        )
    else:
        for key, value in state.attitudes.items():
            state.attitudes[key] = max(0.0, min(100.0, value + delta))
    state.standing = sum(state.attitudes.values()) / len(state.attitudes)


def observers_active(state: GameState) -> bool:
    return state.observers_start_day <= state.day <= state.observers_until_day


def add_civilian_deaths(state: GameState, district_id: str, n: int) -> None:
    n = int(n)
    state.stats.civilian_deaths += n
    district = state.districts[district_id]
    district.support = max(0.0, district.support - 0.04 * n)
    district.grievance = min(1.0, district.grievance + 0.05 * n)
    loss = 1.5 * n
    if district.press_embed or observers_active(state):
        loss *= state.coeffs.incident_standing_multiplier
    change_standing(state, -loss)
    district.incident_week = state.week


def add_friendly_deaths(state: GameState, n: int) -> None:
    state.stats.friendly_deaths += int(n)


def week_end_day(state: GameState) -> int:
    return state.week * 7
