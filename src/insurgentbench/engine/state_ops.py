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
