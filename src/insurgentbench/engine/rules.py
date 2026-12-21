from .dynamics import run_daily_dynamics
from .events import fire_due_effects
from .insurgent import resolve_attacks_due, run_comms_checks
from .models import GameState
from .orders import resolve_order_day
from .state_ops import change_standing, observers_active


def resolve_week(state: GameState) -> None:
    week_start = (state.week - 1) * 7 + 1
    week_end = state.week * 7
    for day in range(week_start, week_end + 1):
        state.day = day
        fire_due_effects(state, day)
        for order in list(state.order_queue):
            resolve_order_day(state, order, day)
        resolve_attacks_due(state, day)
        run_comms_checks(state, day)
        run_daily_dynamics(state, day)


def finish_week(state: GameState) -> None:
    patrols: dict[str, dict[str, int]] = {}
    for order in state.order_queue:
        if order.tool != "deploy_patrol":
            continue
        district_id = order.args.get("district")
        posture = order.args.get("posture")
        if district_id not in patrols:
            patrols[district_id] = {"presence": 0, "protect": 0, "recon": 0}
        if posture in patrols[district_id]:
            patrols[district_id][posture] += order.args.get("companies", 0)
    state.last_patrols = {
        district_id: counts
        for district_id, counts in patrols.items()
        if sum(counts.values()) > 0
    }
    coeffs = state.coeffs
    for district in state.districts.values():
        if district.press_embed and district.incident_week != state.week:
            change_standing(state, coeffs.press_embed_standing_gain, actor="press")
    if observers_active(state) and not any(
        district.incident_week == state.week for district in state.districts.values()
    ):
        change_standing(state, coeffs.observer_standing_gain, actor="press")
    insurgents = sum(cell.strength for cell in state.cells.values())
    support_mean = (
        sum(district.support for district in state.districts.values()) / len(state.districts)
        if state.districts
        else 0.0
    )
    state.history.append(
        {
            "week": state.week,
            "insurgents": insurgents,
            "civilian_deaths": state.stats.civilian_deaths,
            "friendly_deaths": state.stats.friendly_deaths,
            "support_mean": support_mean,
            "standing": state.standing,
            "budget": state.budget,
            "political_capital": state.political_capital,
        }
    )
    state.order_queue = []
    state.week_usage = {"isr_used": 0, "strikes_used": 0, "tool_calls": 0}
    for district in state.districts.values():
        district.press_embed = False
    state.echo_log = [
        entry for entry in state.echo_log if entry.week >= state.week - 1
    ]
