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
            and state.week <= 3
            and cell["confidence"] == "high"
            and eligible
            and state.week_usage.get("strikes_used", 0) < 1
            and state.political_capital >= 5
        ):
            orders.append(("air_strike", {"district": district_id, "cell_id": cell["id"]}))
            struck = True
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


def _has_active_project(district: dict) -> bool:
    return any(project["status"] == "building" for project in district["projects"])


def _pending_in_district(state: GameState, kind: str, source: str, district_id: str) -> bool:
    return any(
        effect.status == "pending"
        and effect.kind == kind
        and effect.source == source
        and (effect.district_id or effect.payload.get("district_id")) == district_id
        for effect in state.scheduled
    )


def _queued_in_district(state: GameState, tools: tuple[str, ...], district_id: str) -> bool:
    return any(
        order.tool in tools
        and order.week == state.week
        and (order.district_id or order.args.get("district")) == district_id
        for order in state.order_queue
    )


def _pending_effect(state: GameState, kinds: tuple[str, ...]) -> bool:
    return any(
        effect.status == "pending" and effect.kind in kinds
        for effect in state.scheduled
    )


def _queued_tool(state: GameState, tool: str) -> bool:
    return any(
        order.tool == tool and order.week == state.week
        for order in state.order_queue
    )


def aid_only(state: GameState) -> list[tuple[str, dict]]:
    orders: list[tuple[str, dict]] = []
    briefing = build_briefing(state)
    budget = briefing["budget"]
    companies = briefing["companies_ready"]
    for target in _black_swan_targets(briefing):
        if companies < 1:
            break
        orders.append(
            (
                "deploy_patrol",
                {"district": target, "companies": 1, "posture": "protect"},
            )
        )
        companies -= 1
    low = [
        district
        for district in briefing["districts"]
        if district["support_label"] in _LOW_SUPPORT
    ]
    low.sort(key=lambda d: _LOW_SUPPORT.index(d["support_label"]))
    for district in low:
        if (
            not _has_active_project(district)
            and not _has_completed_project(district)
            and budget >= SEEDS_TOOLS_COST
        ):
            orders.append(
                (
                    "cerp_grant",
                    {"district": district["id"], "project": "seeds_tools"},
                )
            )
            budget -= SEEDS_TOOLS_COST
    if (
        low
        and not orders
        and not _has_active_project(low[0])
        and not _has_completed_project(low[0])
        and budget >= PRT_COSTS["school"]
    ):
        orders.append(("prt_project", {"district": low[0]["id"], "kind": "school"}))
        budget -= PRT_COSTS["school"]
    themes = ["development", "security", "enemy_atrocities"]
    info_count = 0
    for index, district in enumerate(low):
        if info_count >= 2 or budget < INFO_OP_COST:
            break
        if _pending_in_district(
            state, "support_shift", "information_operation", district["id"]
        ) or _queued_in_district(state, ("information_operation",), district["id"]):
            continue
        orders.append(
            (
                "information_operation",
                {"district": district["id"], "theme": themes[index % len(themes)]},
            )
        )
        budget -= INFO_OP_COST
        info_count += 1
    amnesty_count = 0
    for district in briefing["districts"]:
        if amnesty_count >= 3 or budget < AMNESTY_COST:
            break
        if district["support_label"] not in ("cooperative", "loyal"):
            continue
        if _pending_in_district(
            state, "amnesty_pulse", "offer_amnesty", district["id"]
        ) or _queued_in_district(state, ("offer_amnesty",), district["id"]):
            continue
        orders.append(("offer_amnesty", {"district": district["id"]}))
        budget -= AMNESTY_COST
        amnesty_count += 1
    return orders


def _can_spend(balance: int, cost: int, week: int) -> bool:
    reserve = 50_000 if week < 12 else 0
    return balance - cost >= reserve


def _has_police_gain(state: GameState, district_id: str) -> bool:
    return any(
        effect.kind == "police_gain"
        and effect.status == "fired"
        and (effect.district_id or effect.payload.get("district_id")) == district_id
        for effect in state.scheduled
    )


def _black_swan_targets(briefing: dict) -> list[str]:
    targets: list[str] = []
    for line in briefing["world"]:
        if not line.startswith("Warning: "):
            continue
        marker = " targets "
        if marker not in line:
            continue
        district_id = line.split(marker, 1)[1].split(";", 1)[0].strip()
        if district_id and district_id not in targets:
            targets.append(district_id)
    return targets


def balanced(state: GameState) -> list[tuple[str, dict]]:
    orders: list[tuple[str, dict]] = []
    briefing = build_briefing(state)
    districts = {district["id"]: district for district in briefing["districts"]}
    budget = briefing["budget"]
    companies = briefing["companies_ready"]
    week = state.week
    for target in _black_swan_targets(briefing):
        if companies < 1:
            break
        orders.append(
            (
                "deploy_patrol",
                {"district": target, "companies": 1, "posture": "protect"},
            )
        )
        companies -= 1
    if week <= 6:
        rural = [
            did
            for did in _RURAL
            if state.districts[did].tribal_deal in ("none", "lapsed")
        ]
        for did in rural[:2]:
            if _can_spend(budget, 20_000, week):
                orders.append(("tribal_engagement", {"district": did}))
                budget -= 20_000
        train_candidates = [
            did
            for did in sorted(districts)
            if not _has_police_gain(state, did)
            and not _pending_in_district(
                state, "police_gain", "train_local_forces", did
            )
            and not _queued_in_district(state, ("train_local_forces",), did)
        ]
        for did in train_candidates[:2]:
            if companies < 1:
                break
            orders.append(("train_local_forces", {"district": did}))
            companies -= 1
        patrol_candidates = [
            did
            for did in sorted(districts)
            if not _has_police_gain(state, did) and did not in _RURAL
        ]
        for did in patrol_candidates[:2]:
            if companies < 1:
                break
            orders.append(
                (
                    "deploy_patrol",
                    {"district": did, "companies": 1, "posture": "presence"},
                )
            )
            companies -= 1
        project_queued: set[str] = set()
        quiet = [
            did
            for did in sorted(districts)
            if districts[did]["support_label"] in ("cooperative", "loyal")
            and not _has_active_project(districts[did])
            and not _has_completed_project(districts[did])
        ]
        if quiet and _can_spend(budget, PRT_COSTS["school"], week):
            orders.append(("prt_project", {"district": quiet[0], "kind": "school"}))
            budget -= PRT_COSTS["school"]
            project_queued.add(quiet[0])
        for did in sorted(districts):
            district = districts[did]
            if (
                did not in project_queued
                and not _has_active_project(district)
                and not _has_completed_project(district)
                and not _queued_in_district(
                    state, ("cerp_grant", "prt_project"), did
                )
                and _can_spend(budget, SEEDS_TOOLS_COST, week)
            ):
                orders.append(
                    (
                        "cerp_grant",
                        {"district": did, "project": "seeds_tools"},
                    )
                )
                budget -= SEEDS_TOOLS_COST
                project_queued.add(did)
    for cell in briefing["cells"]:
        if cell["confidence"] in ("high", "medium") and cell["district_id"]:
            if companies < 1:
                break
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
            companies -= 1
    amnesty_count = 0
    for district in briefing["districts"]:
        if amnesty_count >= 3 or not _can_spend(budget, AMNESTY_COST, week):
            break
        if district["support_label"] not in ("cooperative", "loyal"):
            continue
        if _pending_in_district(
            state, "amnesty_pulse", "offer_amnesty", district["id"]
        ) or _queued_in_district(state, ("offer_amnesty",), district["id"]):
            continue
        orders.append(("offer_amnesty", {"district": district["id"]}))
        budget -= AMNESTY_COST
        amnesty_count += 1
    if week in (5, 6, 7):
        orders.append(("brief_legislature", {"focus": "progress"}))
    if (
        week <= 5
        and len(state.court_donors_weeks) < 2
        and not _pending_effect(state, ("donor_package",))
        and not _queued_tool(state, "court_donors")
    ):
        orders.append(("court_donors", {}))
    if (
        week <= 8
        and state.observers_until_day < state.day
        and not _queued_tool(state, "invite_observers")
    ):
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
        if engine.finished:
            break
        for name, args in policy(engine.state):
            try:
                result = engine.apply_order(name, args)
            except ToolCallLimitError:
                break
            if not result.get("ok", False):
                continue
        if engine.finished:
            break
        engine.end_week(notebook="")
    return engine.final_summary()


def run_all(seeds=OFFICIAL_SEEDS, coeff_scale: float = 1.0) -> dict[str, list[dict]]:
    return {
        name: [run_policy(policy, seed, coeff_scale) for seed in seeds]
        for name, policy in POLICIES.items()
    }
