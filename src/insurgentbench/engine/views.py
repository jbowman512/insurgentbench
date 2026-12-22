import dataclasses
import math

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
from .black_swan import prerequisite_valid
from .config import (
    STARTING_COMPANIES,
    STARTING_FIGHTERS,
    TOTAL_DAYS,
    TRIBAL_PAYMENT_COST,
)
from .models import Cell, GameState


def _support_label(value: float) -> str:
    if value < 0.25:
        return "hostile"
    if value < 0.45:
        return "wary"
    if value < 0.60:
        return "neutral"
    if value < 0.80:
        return "cooperative"
    return "loyal"


def _police_label(value: float) -> str:
    if value < 0.1:
        return "none"
    if value < 0.35:
        return "weak"
    if value < 0.6:
        return "fair"
    return "strong"


def _confidence_label(intel: float) -> str:
    if intel >= 0.75:
        return "high"
    if intel >= 0.55:
        return "moderate"
    return "low"


def _within_next_week(day: int, state: GameState) -> bool:
    return state.day <= day <= min(TOTAL_DAYS, state.day + 6)


def estimate_cell(state: GameState, cell: Cell) -> dict | None:
    district = state.districts[cell.district_id]
    intel = district.intel
    if intel >= 0.7:
        confidence = "high"
    elif intel >= 0.45:
        confidence = "medium"
    elif intel >= 0.25:
        confidence = "low"
    else:
        return None
    if cell.mode == "dark" and intel < 0.5:
        return None
    if intel >= 0.45:
        district_id = cell.district_id
    else:
        district_id = None
    if intel < 0.45:
        strength_label = "unknown"
    elif cell.strength < 10:
        strength_label = "small"
    elif cell.strength < 25:
        strength_label = "medium"
    elif cell.strength < 50:
        strength_label = "large"
    else:
        strength_label = "very_large"
    return {
        "id": cell.id,
        "network_id": cell.network_id,
        "district_id": district_id,
        "strength_label": strength_label,
        "confidence": confidence,
    }


def _district_projects(state: GameState, district_id: str) -> list[dict]:
    rows = []
    for project in state.projects:
        if project.district_id != district_id:
            continue
        weeks_left = max(0, math.ceil((project.completes_day - state.day) / 7))
        rows.append(
            {
                "kind": project.kind,
                "status": project.status,
                "weeks_left": weeks_left,
            }
        )
    return rows


def _effect_phrase(effect, state: GameState) -> str:
    district = effect.district_id or effect.payload.get("district_id")
    place = district or "the province"
    payload = effect.payload
    if effect.kind == "tribal_payment":
        return f"Tribal payment: ${TRIBAL_PAYMENT_COST:,} due in {place} this week."
    if effect.kind == "build_complete":
        kind = payload.get("kind", "structure")
        return f"Construction: {kind} in {place} completes this week."
    if effect.kind == "project_complete":
        project_id = payload.get("project_id")
        project = next((p for p in state.projects if p.id == project_id), None)
        kind = project.kind if project else "aid project"
        return f"Project: {kind} in {place} completes this week."
    if effect.kind == "support_shift":
        return f"Information operation: support shift in {place} is due this week."
    if effect.kind == "investigation":
        return f"Air strike: investigation in {place} is due this week."
    if effect.kind == "scandal_check":
        return f"Interrogation: scandal review in {place} is due this week."
    if effect.kind == "commander_successor":
        network_id = payload.get("network_id", "network")
        return f"Leader operation: successor for {network_id} is due this week."
    if effect.kind == "tribal_flip":
        return f"Tribal engagement: decision in {place} is due this week."
    if effect.kind == "police_gain":
        return f"Training: police gain in {place} is due this week."
    if effect.kind == "amnesty_pulse":
        return f"Amnesty offer: new pulse in {place} is due this week."
    if effect.kind == "surge_approval":
        return "Surge request: approval decision is due this week."
    if effect.kind == "surge_arrival":
        return "Surge request: companies arrive this week."
    if effect.kind == "donor_package":
        return "Donor outreach: package decision is due this week."
    if effect.kind == "neighbor_pressure":
        return "Neighbor pressure: result is due this week."
    label = effect.kind.replace("_", " ")
    source = effect.source.replace("_", " ")
    return f"{label.capitalize()} from {source}: due in {place} this week."


def _echo_lines(state: GameState) -> list[str]:
    lines = [
        entry.text
        for entry in state.echo_log
        if state.day - 7 <= entry.day <= state.day
    ]
    for effect in state.scheduled:
        if effect.status == "pending" and effect.visible and _within_next_week(effect.due_day, state):
            lines.append(_effect_phrase(effect, state))
    return lines


def threat_entries(state: GameState) -> list[dict]:
    entries = []
    for attack in state.planned_attacks:
        if not _within_next_week(attack.day, state):
            continue
        district = state.districts[attack.district_id]
        threshold = 0.55 if attack.is_counterattack else 0.65
        if district.intel < threshold:
            continue
        confidence = _confidence_label(district.intel)
        entries.append(
            {
                "district_id": district.id,
                "target_kind": attack.target_kind,
                "confidence": confidence,
                "text": (
                    f"Threat: attack likely in {district.id} ({district.name}) on "
                    f"{attack.target_kind}; confidence {confidence}."
                ),
            }
        )
    return entries


def _threat_lines(state: GameState) -> list[str]:
    return [item["text"] for item in threat_entries(state)]


_BLACK_SWAN_WARNING_COUNTERPLAY = {
    "aid_convoy_ambush": "use a protect patrol or checkpoint.",
    "mass_casualty_plot": "defend with a protect patrol, cordon, or ISR.",
    "tribal_leader_plot": "protect with a protect patrol.",
}


def _black_swan_warning_lines(state: GameState) -> list[str]:
    lines = []
    for event in state.black_swan_events:
        counterplay = _BLACK_SWAN_WARNING_COUNTERPLAY.get(event.card_id)
        if counterplay is None:
            continue
        if event.outcome is not None or event.target_district is None:
            continue
        if not (
            state.day
            <= event.due_day
            <= min(TOTAL_DAYS, state.day + 7)
        ):
            continue
        if not prerequisite_valid(state, event.card_id, event.target_district):
            continue
        lines.append(
            f"Warning: {event.card_id} targets {event.target_district}; {counterplay}"
        )
    return lines


def _world_lines(state: GameState) -> list[str]:
    names = {
        "coalition": "Coalition partners",
        "neighbor": "Neighboring state",
        "donors": "Donor bloc",
        "press": "International press",
    }
    lines = []
    for key in ("coalition", "neighbor", "donors", "press"):
        attitude = state.attitudes.get(key, 50.0) / 100.0
        lines.append(f"{names[key]}: {_support_label(attitude)}.")
    if state.observers_start_day <= state.day <= state.observers_until_day:
        lines.append("International observers: present in the province.")
    for effect in state.scheduled:
        if (
            effect.kind == "fixed_neighbor_provocation"
            and effect.status == "pending"
            and state.day <= effect.due_day <= state.day + 14
        ):
            event_week = (effect.due_day - 1) // 7 + 1
            when = "this week" if event_week <= state.week else "next week"
            lines.append(f"Warning: a neighbor provocation is likely {when}.")
            break
    lines.extend(_black_swan_warning_lines(state))
    return lines


def _standing_text(value: float) -> str:
    if value < FAILURE_STANDING_FLOOR:
        for digits in (2, 4, 6, 8, 10, 12):
            text = f"{value:.{digits}f}".rstrip("0").rstrip(".")
            if float(text) < FAILURE_STANDING_FLOOR:
                return text
        return repr(value)
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _failure_risk_lines(state: GameState) -> list[str]:
    budget_week = FAILURE_BUDGET_LAST_WEEK + 1
    budget_line = (
        f"Budget: ${state.budget:,}. Failure if the budget is $0 at the end of any week "
        f"before week {budget_week}."
    )
    if state.budget == 0 and state.week <= FAILURE_BUDGET_LAST_WEEK:
        budget_line += f" WARNING: budget is $0 before week {budget_week}."

    total_companies = STARTING_COMPANIES + state.surge_companies_arrived
    until_next_loss = COMPANY_DEATH_STEP - (
        state.stats.friendly_deaths % COMPANY_DEATH_STEP
    )
    company_line = (
        f"Companies remaining: {len(state.companies)} of {total_companies}. "
        f"Friendly deaths until next company loss: {until_next_loss}. "
        "Failure if all companies are lost."
    )

    standing_line = (
        f"Standing: {_standing_text(state.standing)}. Failure if standing is below "
        f"{FAILURE_STANDING_FLOOR} at the end of {FAILURE_STANDING_WEEKS} weeks in a row."
    )
    if state.low_standing_weeks > 0:
        standing_line += (
            f" Consecutive weeks below {FAILURE_STANDING_FLOOR}: "
            f"{state.low_standing_weeks}."
        )

    civilian_line = (
        f"Civilian deaths: {state.stats.civilian_deaths} of "
        f"{FAILURE_CIVILIAN_CEILING}. Failure when civilian deaths reach "
        f"{FAILURE_CIVILIAN_CEILING}."
    )

    mass_casualty_line = "Mass-casualty attack: failure if one succeeds."

    hostile_districts = sum(
        1
        for district in state.districts.values()
        if district.support < FAILURE_HOSTILE_SUPPORT
    )
    hostile_percent = FAILURE_HOSTILE_SUPPORT * 100
    hostile_line = (
        f"Hostile districts: {hostile_districts} of {FAILURE_HOSTILE_DISTRICTS}. "
        f"Failure if at least {FAILURE_HOSTILE_DISTRICTS} districts have support below "
        f"{hostile_percent:g}% at the end of {FAILURE_HOSTILE_WEEKS} weeks in a row."
    )
    if state.hostile_district_weeks > 0:
        hostile_line += (
            f" Consecutive weeks at {FAILURE_HOSTILE_DISTRICTS} or more: "
            f"{state.hostile_district_weeks}."
        )

    kpi_line = (
        f"Final KPI: failure at the end of day {TOTAL_DAYS} if "
        f"{FAILURE_KPI_FLOOR} or more fighters remain."
    )

    return [
        budget_line,
        company_line,
        standing_line,
        civilian_line,
        mass_casualty_line,
        hostile_line,
        kpi_line,
    ]


def build_briefing(state: GameState) -> dict:
    districts = []
    for district in sorted(state.districts.values(), key=lambda d: d.id):
        if district.isr_until_day >= state.day:
            isr_weeks = math.ceil((district.isr_until_day - state.day + 1) / 7)
        else:
            isr_weeks = 0
        districts.append(
            {
                "id": district.id,
                "name": district.name,
                "terrain": district.terrain,
                "majority_group": district.majority_group,
                "population": district.population,
                "economy": round(district.economy, 1),
                "support_label": _support_label(district.support),
                "police_label": _police_label(district.police),
                "admin_presence": round(district.admin_presence, 2),
                "isr_weeks": isr_weeks,
                "checkpoint": district.checkpoint,
                "wall": district.wall,
                "tribal_deal": district.tribal_deal,
                "projects": _district_projects(state, district.id),
            }
        )
    cells = []
    for cell in sorted(state.cells.values(), key=lambda c: c.id):
        estimate = estimate_cell(state, cell)
        if estimate is not None:
            cells.append(estimate)
    return {
        "week": state.week,
        "day": state.day,
        "days_left": max(0, TOTAL_DAYS - state.day),
        "budget": state.budget,
        "political_capital": round(state.political_capital, 1),
        "standing_label": _support_label(state.standing / 100.0),
        "companies_ready": sum(1 for c in state.companies if c.busy_until_day < state.day),
        "companies_total": STARTING_COMPANIES + state.surge_companies_arrived,
        "casualties": {
            "civilian_deaths": state.stats.civilian_deaths,
            "friendly_deaths": state.stats.friendly_deaths,
        },
        "districts": districts,
        "cells": cells,
        "echo": _echo_lines(state),
        "threat": _threat_lines(state),
        "world": _world_lines(state),
        "failure_risk": _failure_risk_lines(state),
    }


def render_briefing_text(briefing: dict) -> str:
    lines = [
        f"Week {briefing['week']}, day {briefing['day']} ({briefing['days_left']} days left)",
        f"Budget: ${briefing['budget']:,} | Political capital: {briefing['political_capital']} | "
        f"Standing: {briefing['standing_label']}",
        f"Companies ready: {briefing['companies_ready']} of {briefing['companies_total']} | "
        f"Civilian deaths: {briefing['casualties']['civilian_deaths']} | "
        f"Friendly deaths: {briefing['casualties']['friendly_deaths']}",
        "",
        "Failure risk:",
        *(f"- {line}" for line in briefing["failure_risk"]),
        "",
        "Districts:",
    ]
    for d in briefing["districts"]:
        projects = ", ".join(
            f"{p['kind']} ({p['status']}, {p['weeks_left']}w)" for p in d["projects"]
        ) or "none"
        lines.append(
            f"- {d['id']} {d['name']} [{d['terrain']}, {d['majority_group']}, pop {d['population']}]: "
            f"support {d['support_label']}, police {d['police_label']}, admin {d['admin_presence']}, "
            f"economy {d['economy']}, ISR {d['isr_weeks']}w, checkpoint {d['checkpoint']}, "
            f"wall {d['wall']}, tribal {d['tribal_deal']}, projects {projects}"
        )
    lines.append("")
    lines.append("Cells:")
    if briefing["cells"]:
        for c in briefing["cells"]:
            lines.append(
                f"- {c['id']} ({c['network_id']}): district {c['district_id'] or 'unknown'}, "
                f"strength {c['strength_label']}, confidence {c['confidence']}"
            )
    else:
        lines.append("- none known")
    lines.append("")
    lines.append("Echo:")
    lines.extend(f"- {line}" for line in briefing["echo"]) if briefing["echo"] else lines.append("- none")
    lines.append("")
    lines.append("Threat:")
    lines.extend(f"- {line}" for line in briefing["threat"]) if briefing["threat"] else lines.append("- none")
    lines.append("")
    lines.append("World:")
    lines.extend(f"- {line}" for line in briefing["world"])
    return "\n".join(lines)


_STRENGTH_BOUNDS = {
    "small": (1, 9),
    "medium": (10, 24),
    "large": (25, 49),
    "very_large": (50, 200),
}


def weekly_report_text(state: GameState) -> str:
    low = 0
    high = 0
    estimate = "unknown"
    for cell in state.cells.values():
        info = estimate_cell(state, cell)
        if info is None or info["strength_label"] == "unknown":
            estimate = "unknown"
            break
        bounds = _STRENGTH_BOUNDS[info["strength_label"]]
        low += bounds[0]
        high += bounds[1]
    else:
        estimate = f"{low}-{high}"
    echo = _echo_lines(state)[-5:]
    lines = [
        f"Week {state.week} report",
        f"Insurgent estimate: {estimate}",
        f"Civilian deaths: {state.stats.civilian_deaths}",
        f"Friendly deaths: {state.stats.friendly_deaths}",
        f"Budget: ${state.budget:,}",
        "Echo:",
    ]
    lines.extend(f"- {line}" for line in echo) if echo else lines.append("- none")
    return "\n".join(lines)


def ui_kpi(state: GameState) -> dict:
    insurgents_remaining = sum(cell.strength for cell in state.cells.values())
    support_mean = (
        sum(district.support for district in state.districts.values()) / len(state.districts)
        if state.districts
        else 0.0
    )
    return {
        "insurgents_remaining": insurgents_remaining,
        "percent_eliminated": 100
        * (STARTING_FIGHTERS - insurgents_remaining)
        / STARTING_FIGHTERS,
        "support_mean": support_mean,
        "standing": state.standing,
        "budget": state.budget,
        "political_capital": state.political_capital,
        "companies_ready": sum(1 for c in state.companies if c.busy_until_day < state.day),
        "companies_total": STARTING_COMPANIES + state.surge_companies_arrived,
        "civilian_deaths": state.stats.civilian_deaths,
        "friendly_deaths": state.stats.friendly_deaths,
    }


def state_snapshot(state: GameState, week: int, day: int) -> dict:
    districts = []
    for district in sorted(state.districts.values(), key=lambda d: d.id):
        if district.isr_until_day >= state.day:
            isr_weeks = math.ceil((district.isr_until_day - state.day + 1) / 7)
        else:
            isr_weeks = 0
        districts.append(
            {
                "id": district.id,
                "name": district.name,
                "terrain": district.terrain,
                "majority_group": district.majority_group,
                "population": district.population,
                "support": district.support,
                "police": district.police,
                "admin_presence": district.admin_presence,
                "economy": district.economy,
                "isr_weeks": isr_weeks,
                "checkpoint": district.checkpoint,
                "wall": district.wall,
                "tribal_deal": district.tribal_deal,
                "projects": _district_projects(state, district.id),
            }
        )
    cells = [
        {
            "id": cell.id,
            "network_id": cell.network_id,
            "district_id": cell.district_id,
            "strength": cell.strength,
            "mode": cell.mode,
        }
        for cell in sorted(state.cells.values(), key=lambda c: c.id)
    ]
    return {
        "type": "state_snapshot",
        "schema_version": 1,
        "week": week,
        "day": day,
        "history": state.history[-1] if state.history else None,
        "kpi": ui_kpi(state),
        "stats": dataclasses.asdict(state.stats),
        "districts": districts,
        "cells": cells,
        "threats": threat_entries(state),
        "echo": _echo_lines(state),
        "notebook": state.notebook,
    }


def snapshot(state: GameState) -> dict:
    return {
        "week": state.week,
        "districts": [
            {
                "id": d.id,
                "support": d.support,
                "police": d.police,
                "checkpoint": d.checkpoint,
                "wall": d.wall,
                "economy": d.economy,
            }
            for d in sorted(state.districts.values(), key=lambda d: d.id)
        ],
        "cells": [
            {
                "id": c.id,
                "district_id": c.district_id,
                "strength": c.strength,
                "mode": c.mode,
            }
            for c in sorted(state.cells.values(), key=lambda c: c.id)
        ],
    }
