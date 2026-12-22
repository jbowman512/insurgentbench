from .balance import (
    COMPANY_DEATH_STEP,
    FAILURE_BUDGET_LAST_WEEK,
    FAILURE_CIVILIAN_CEILING,
    FAILURE_HOSTILE_DISTRICTS,
    FAILURE_HOSTILE_SUPPORT,
    FAILURE_HOSTILE_WEEKS,
    FAILURE_KPI_FLOOR,
    FAILURE_STANDING_FLOOR,
    FAILURE_STANDING_WEEKS,
)
from .config import STARTING_COMPANIES, WEEKS
from .dynamics import run_daily_dynamics
from .events import fire_due_effects
from .insurgent import resolve_attacks_due, run_comms_checks
from .models import GameState, fresh_week_usage
from .orders import resolve_order_day
from .state_ops import change_standing, observers_active

_PRESS_EMBED_OPERATIONS = (
    "deploy_patrol",
    "cordon_and_search",
    "night_raid",
    "target_leader",
    "air_strike",
    "train_local_forces",
)


def _press_operation_district(state: GameState, order) -> str | None:
    if order.tool == "target_leader":
        cell = state.cells.get(order.args.get("cell_id"))
        return cell.district_id if cell is not None else None
    return order.args.get("district")


def _press_operation_districts(state: GameState) -> set[str]:
    districts = set()
    for order in state.order_queue:
        if order.tool not in _PRESS_EMBED_OPERATIONS:
            continue
        district_id = _press_operation_district(state, order)
        if district_id is not None:
            districts.add(district_id)
    return districts


def apply_company_attrition(state: GameState) -> None:
    total = STARTING_COMPANIES + state.surge_companies_arrived
    target_lost = min(total, state.stats.friendly_deaths // COMPANY_DEATH_STEP)
    current_lost = total - len(state.companies)
    remove_count = max(0, target_lost - current_lost)
    if remove_count <= 0:
        return
    ordered = sorted(state.companies, key=lambda company: int(company.id))
    removed_ids = {company.id for company in ordered[-remove_count:]}
    state.companies = [
        company for company in state.companies if company.id not in removed_ids
    ]


def check_failures(state: GameState) -> str | None:
    if state.standing < FAILURE_STANDING_FLOOR:
        state.low_standing_weeks += 1
    else:
        state.low_standing_weeks = 0
    hostile_districts = sum(
        1
        for district in state.districts.values()
        if district.support < FAILURE_HOSTILE_SUPPORT
    )
    if hostile_districts >= FAILURE_HOSTILE_DISTRICTS:
        state.hostile_district_weeks += 1
    else:
        state.hostile_district_weeks = 0

    if not state.companies:
        return "force_exhausted"
    if state.mass_casualty_succeeded:
        return "mass_casualty_attack"
    if state.stats.civilian_deaths >= FAILURE_CIVILIAN_CEILING:
        return "civilian_death_ceiling"
    if state.budget <= 0 and state.week <= FAILURE_BUDGET_LAST_WEEK:
        return "budget_zero"
    if state.low_standing_weeks >= FAILURE_STANDING_WEEKS:
        return "political_collapse"
    if state.hostile_district_weeks >= FAILURE_HOSTILE_WEEKS:
        return "loss_of_control"
    if (
        state.week == WEEKS
        and sum(cell.strength for cell in state.cells.values()) >= FAILURE_KPI_FLOOR
    ):
        return "kpi_floor"
    return None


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
    apply_company_attrition(state)
    coeffs = state.coeffs
    press_operation_districts = _press_operation_districts(state)
    for district in state.districts.values():
        if (
            district.press_embed
            and district.incident_week != state.week
            and district.id in press_operation_districts
        ):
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
    state.week_usage = fresh_week_usage()
    for district in state.districts.values():
        district.press_embed = False
