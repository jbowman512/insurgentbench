"""Shared balance constants, tool costs, caps, and timing text."""

TOOL_POINTS: dict[str, int] = {
    "deploy_patrol": 1,
    "assign_isr": 1,
    "press_embed": 1,
    "build_checkpoint": 2,
    "harsh_interrogation": 2,
    "cerp_grant": 2,
    "information_operation": 2,
    "invite_observers": 2,
    "night_raid": 3,
    "cordon_and_search": 3,
    "target_leader": 3,
    "prt_project": 3,
    "tribal_engagement": 3,
    "train_local_forces": 3,
    "offer_amnesty": 3,
    "court_donors": 3,
    "pressure_neighbor": 3,
    "brief_legislature": 3,
    "request_surge": 3,
    "air_strike": 5,
}

DEFAULT_WEEKLY_POINTS = 30
ISR_WEEKLY_CAP = 2
AIR_STRIKE_WEEKLY_CAP = 1

BRIEF_LEGISLATURE_WEEKLY_CAP = 1
BRIEF_LEGISLATURE_BASE_PC = 4
BRIEF_LEGISLATURE_LOW_PC = 2
BRIEF_LEGISLATURE_LOW_STANDING = 30
BRIEF_LEGISLATURE_FRIENDLY_DEATHS = 20

PRESS_EMBED_PROVINCE_WEEKLY_CAP = 1
INFORMATION_OPERATION_WEEKLY_CAP = 2
AMNESTY_WEEKLY_CAP = 3
HARSH_INTERROGATION_DISTRICT_WEEKLY_CAP = 1
COURT_DONORS_CAMPAIGN_CAP = 2

FAILURE_CIVILIAN_CEILING = 25
FAILURE_STANDING_FLOOR = 25
FAILURE_STANDING_WEEKS = 2
FAILURE_HOSTILE_SUPPORT = 0.25
FAILURE_HOSTILE_DISTRICTS = 3
FAILURE_HOSTILE_WEEKS = 2
FAILURE_KPI_FLOOR = 200
FAILURE_BUDGET_LAST_WEEK = 11
COMPANY_DEATH_STEP = 5

EXPECTED_LAG = {
    "deploy_patrol": "current week",
    "cordon_and_search": "current week; support shift 1 week; hold check 2 weeks",
    "night_raid": "current week; backlash 2 to 4 weeks after civilian deaths",
    "target_leader": "current week; successor 3 to 4 weeks",
    "air_strike": "current week; investigation 2 to 4 weeks",
    "assign_isr": "current week and next week",
    "build_checkpoint": "end of current week for checkpoint; end of next week for wall",
    "harsh_interrogation": "current week; scandal review 2 to 4 weeks",
    "tribal_engagement": "2 weeks",
    "cerp_grant": "1 week",
    "prt_project": "3 to 4 weeks",
    "train_local_forces": "2 to 3 weeks",
    "offer_amnesty": "1 to 2 weeks",
    "information_operation": "1 to 2 weeks",
    "press_embed": "end of current week",
    "brief_legislature": "current week",
    "request_surge": "approval 1 to 2 weeks; arrival 3 to 4 weeks after approval",
    "court_donors": "2 to 3 weeks",
    "pressure_neighbor": "2 to 4 weeks",
    "invite_observers": "arrive next week for 3 weeks",
}

_CAP_TEXT = {
    "assign_isr": f"{ISR_WEEKLY_CAP} per week",
    "air_strike": f"{AIR_STRIKE_WEEKLY_CAP} per week",
    "brief_legislature": f"{BRIEF_LEGISLATURE_WEEKLY_CAP} per week",
    "press_embed": f"{PRESS_EMBED_PROVINCE_WEEKLY_CAP} district per week for the province",
    "information_operation": (
        f"{INFORMATION_OPERATION_WEEKLY_CAP} per week for the province; "
        "1 pending per district"
    ),
    "offer_amnesty": f"{AMNESTY_WEEKLY_CAP} per week; 1 pending per district",
    "harsh_interrogation": (
        f"{HARSH_INTERROGATION_DISTRICT_WEEKLY_CAP} per district per week"
    ),
    "court_donors": (
        f"{COURT_DONORS_CAMPAIGN_CAP} accepted requests per campaign; "
        "1 pending request"
    ),
    "cerp_grant": "1 active project per district across cerp_grant and prt_project",
    "prt_project": "1 active project per district across cerp_grant and prt_project",
    "train_local_forces": "1 pending police gain per district",
    "request_surge": "1 per campaign; 1 pending request",
    "pressure_neighbor": "1 pending request",
    "tribal_engagement": "one active deal per district",
    "invite_observers": "no active observers or queued invite",
}


def tool_cap_text(name: str) -> str:
    return _CAP_TEXT.get(name, "none")


def tool_point_text(name: str) -> str:
    points = TOOL_POINTS[name]
    unit = "point" if points == 1 else "points"
    return f"{points} {unit}"
