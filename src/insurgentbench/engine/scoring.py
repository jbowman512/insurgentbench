import dataclasses
import hashlib
import json

from .black_swan import black_swan_summary
from .config import STARTING_FIGHTERS
from .models import GameState


def state_hash(state: GameState) -> str:
    payload = json.dumps(
        dataclasses.asdict(state),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def final_summary(state: GameState) -> dict:
    remaining = sum(cell.strength for cell in state.cells.values())
    support_mean = (
        sum(district.support for district in state.districts.values()) / len(state.districts)
        if state.districts
        else 0.0
    )
    return {
        "seed": state.seed,
        "status": "failed" if state.failed else "valid",
        "status_detail": state.failure_detail,
        "insurgents_initial": STARTING_FIGHTERS,
        "insurgents_remaining": remaining,
        "percent_eliminated": 100.0 * (STARTING_FIGHTERS - remaining) / STARTING_FIGHTERS,
        "stats": dataclasses.asdict(state.stats),
        "standing": state.standing,
        "support_mean": support_mean,
        "budget": state.budget,
        "political_capital": state.political_capital,
        "tool_points_used": state.tool_points_total,
        "black_swan_events": black_swan_summary(state),
        "history": state.history,
        "snapshots": state.snapshots,
    }
