from .models import EchoEntry, GameState, Grudge, ScheduledEffect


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


def add_civilian_deaths(state: GameState, district_id: str, n: int) -> None:
    state.stats.civilian_deaths += n
    district = state.districts[district_id]
    district.support = max(0.0, district.support - 0.04 * n)
    district.grievance = min(1.0, district.grievance + 0.05 * n)
    state.standing = max(0.0, state.standing - 1.5 * n)
    district.incident_week = state.week


def add_friendly_deaths(state: GameState, n: int) -> None:
    state.stats.friendly_deaths += n


def week_end_day(state: GameState) -> int:
    return state.week * 7
