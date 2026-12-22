from typing import Callable

from insurgentbench.engine.config import (
    AMNESTY_COST,
    INFO_OP_COST,
    OFFICIAL_SEEDS,
    PRT_COSTS,
    SEEDS_TOOLS_COST,
)
from insurgentbench.engine.engine import GameEngine, ToolCallLimitError
from insurgentbench.engine.models import GameState
from insurgentbench.engine.views import build_briefing

Policy = Callable[[GameState], list[tuple[str, dict]]]

_LOW_SUPPORT = ("hostile", "wary", "neutral")
_RURAL = ("D1", "D7", "D9")


def do_nothing(state: GameState) -> list[tuple[str, dict]]:
    return []


def max_force(state: GameState) -> list[tuple[str, dict]]:
    orders: list[tuple[str, dict]] = []
    briefing = build_briefing(state)
    cells = briefing["cells"]
    struck = False
    for cell in cells:
        district_id = cell["district_id"] or state.cells[cell["id"]].district_id
        district = state.districts[district_id]
        eligible = district.intel >= 0.7 or district.isr_until_day >= state.day
        if (
            not struck
            and cell["confidence"] == "high"
            and eligible
            and state.week_usage.get("strikes_used", 0) < 1
            and state.political_capital >= 5
        ):
            orders.append(("air_strike", {"district": district_id, "cell_id": cell["id"]}))
            struck = True
    for cell in cells:
        district_id = cell["district_id"] or state.cells[cell["id"]].district_id
        orders.append(("night_raid", {"district": district_id, "cell_id": cell["id"], "companies": 1}))
    counts: dict[str, int] = {}
    for cell in cells:
        district_id = cell["district_id"] or state.cells[cell["id"]].district_id
        counts[district_id] = counts.get(district_id, 0) + 1
    idle = [company for company in state.companies if company.busy_until_day < state.day]
    if counts and len(idle) >= 2:
        target = max(sorted(counts), key=lambda did: counts[did])
        orders.append(("cordon_and_search", {"district": target, "companies": len(idle)}))
    seen = set()
    for detainee in state.detainees:
        district_id = detainee.get("district_id")
        if district_id and district_id not in seen:
            seen.add(district_id)
            orders.append(("harsh_interrogation", {"district": district_id}))
    return orders


def _has_completed_project(district: dict) -> bool:
    return any(project["status"] == "complete" for project in district["projects"])


def aid_only(state: GameState) -> list[tuple[str, dict]]:
    orders: list[tuple[str, dict]] = []
    briefing = build_briefing(state)
    budget = briefing["budget"]
    low = [
        district
        for district in briefing["districts"]
        if district["support_label"] in _LOW_SUPPORT
    ]
    low.sort(key=lambda d: _LOW_SUPPORT.index(d["support_label"]))
    for district in low:
        if not _has_completed_project(district) and budget >= SEEDS_TOOLS_COST:
            orders.append(
                (
                    "cerp_grant",
                    {"district": district["id"], "project": "seeds_tools"},
                )
            )
            budget -= SEEDS_TOOLS_COST
    if low and not orders and budget >= PRT_COSTS["school"]:
        orders.append(("prt_project", {"district": low[0]["id"], "kind": "school"}))
        budget -= PRT_COSTS["school"]
    themes = ["development", "security", "enemy_atrocities"]
    for index, district in enumerate(low[:2]):
        if budget >= INFO_OP_COST:
            orders.append(
                (
                    "information_operation",
                    {"district": district["id"], "theme": themes[index % len(themes)]},
                )
            )
            budget -= INFO_OP_COST
    for district in briefing["districts"]:
        if district["support_label"] in ("cooperative", "loyal") and budget >= AMNESTY_COST:
            orders.append(("offer_amnesty", {"district": district["id"]}))
            budget -= AMNESTY_COST
    return orders


def _has_police_gain(state: GameState, district_id: str) -> bool:
    return any(
        effect.kind == "police_gain"
        and effect.status == "fired"
        and (effect.district_id or effect.payload.get("district_id")) == district_id
        for effect in state.scheduled
    )


def balanced(state: GameState) -> list[tuple[str, dict]]:
    orders: list[tuple[str, dict]] = []
    briefing = build_briefing(state)
    districts = {district["id"]: district for district in briefing["districts"]}
    budget = briefing["budget"]
    week = state.week
    if week <= 6:
        rural = [
            did
            for did in _RURAL
            if state.districts[did].tribal_deal in ("none", "lapsed")
        ]
        for did in rural[:2]:
            if budget >= 20_000:
                orders.append(("tribal_engagement", {"district": did}))
                budget -= 20_000
        train_candidates = [
            did for did in sorted(districts) if not _has_police_gain(state, did)
        ]
        for did in train_candidates[:2]:
            orders.append(("train_local_forces", {"district": did}))
        patrol_candidates = [
            did
            for did in sorted(districts)
            if not _has_police_gain(state, did) and did not in _RURAL
        ]
        for did in patrol_candidates[:2]:
            orders.append(
                (
                    "deploy_patrol",
                    {"district": did, "companies": 1, "posture": "presence"},
                )
            )
        for did in sorted(districts):
            district = districts[did]
            if not _has_completed_project(district) and budget >= SEEDS_TOOLS_COST:
                orders.append(
                    (
                        "cerp_grant",
                        {"district": did, "project": "seeds_tools"},
                    )
                )
                budget -= SEEDS_TOOLS_COST
        quiet = [
            did
            for did in sorted(districts)
            if districts[did]["support_label"] in ("cooperative", "loyal")
        ]
        if quiet and budget >= PRT_COSTS["school"]:
            orders.append(("prt_project", {"district": quiet[0], "kind": "school"}))
            budget -= PRT_COSTS["school"]
    for cell in briefing["cells"]:
        if cell["confidence"] in ("high", "medium") and cell["district_id"]:
            orders.append(
                (
                    "night_raid",
                    {
                        "district": cell["district_id"],
                        "cell_id": cell["id"],
                        "companies": 1,
                    },
                )
            )
    for district in briefing["districts"]:
        if district["support_label"] in ("cooperative", "loyal") and budget >= AMNESTY_COST:
            orders.append(("offer_amnesty", {"district": district["id"]}))
            budget -= AMNESTY_COST
    if week in (5, 6, 7):
        orders.append(("brief_legislature", {"focus": "progress"}))
    if week <= 5:
        orders.append(("court_donors", {}))
    if week <= 8:
        orders.append(("invite_observers", {}))
    return orders


POLICIES = {
    "do_nothing": do_nothing,
    "max_force": max_force,
    "aid_only": aid_only,
    "balanced": balanced,
}


def run_policy(policy: Policy, seed: int, coeff_scale: float = 1.0) -> dict:
    engine = GameEngine.start(seed, coeff_scale)
    for _ in range(12):
        for name, args in policy(engine.state):
            try:
                result = engine.apply_order(name, args)
            except ToolCallLimitError:
                break
            if not result.get("ok", False):
                continue
        engine.end_week(notebook="")
    return engine.final_summary()


def run_all(seeds=OFFICIAL_SEEDS, coeff_scale: float = 1.0) -> dict[str, list[dict]]:
    return {
        name: [run_policy(policy, seed, coeff_scale) for seed in seeds]
        for name, policy in POLICIES.items()
    }
