import hashlib
import json

from insurgentbench.engine.balance import (
    COMPANY_DEATH_STEP,
    DEFAULT_WEEKLY_POINTS,
    FAILURE_BUDGET_LAST_WEEK,
    FAILURE_CIVILIAN_CEILING,
    FAILURE_HOSTILE_DISTRICTS,
    FAILURE_HOSTILE_SUPPORT,
    FAILURE_HOSTILE_WEEKS,
    FAILURE_KPI_FLOOR,
    FAILURE_STANDING_FLOOR,
    FAILURE_STANDING_WEEKS,
)
from insurgentbench.engine.config import TOTAL_DAYS, WEEKS
from insurgentbench.engine.models import GameState
from insurgentbench.engine.tools import tool_schemas
from insurgentbench.engine.views import build_briefing, render_briefing_text

PROMPT_VERSION = 1

_TOOL_COST_TEXT = {
    "deploy_patrol": "No money cost.",
    "cordon_and_search": "No money cost.",
    "night_raid": "No money cost.",
    "target_leader": "No money cost. Needs high intelligence and one company for the week.",
    "air_strike": "Costs 5 political capital.",
    "assign_isr": "No money cost. Two ISR assets per week.",
    "build_checkpoint": "Costs $10,000 for a checkpoint or $40,000 for a wall.",
    "harsh_interrogation": "No money cost. Needs a detainee in the district.",
    "tribal_engagement": "Costs $20,000 now and $10,000 every 2 weeks.",
    "cerp_grant": "Costs $10,000 to $25,000.",
    "prt_project": "Costs $50,000 to $150,000.",
    "train_local_forces": "No money cost. Needs one company for 2 weeks.",
    "offer_amnesty": "Costs $15,000.",
    "information_operation": "Costs $10,000.",
    "press_embed": "No money cost.",
    "brief_legislature": "No money cost.",
    "request_surge": "Costs 20 political capital.",
    "court_donors": "No money cost.",
    "pressure_neighbor": "Costs 10 political capital.",
    "invite_observers": "No money cost.",
}


def _tool_lines() -> list[str]:
    lines = []
    for schema in tool_schemas():
        props = ", ".join(schema["parameters"]["properties"])
        cost = _TOOL_COST_TEXT.get(schema["name"], "")
        lines.append(
            f"- {schema['name']}({props}): {schema['description']} {cost}".rstrip()
        )
    return lines


def _failure_condition_lines() -> list[str]:
    hostile_percent = FAILURE_HOSTILE_SUPPORT * 100
    return [
        (
            "The aid budget is $0 at the end of any week before week "
            f"{FAILURE_BUDGET_LAST_WEEK + 1}. A $0 budget on day {TOTAL_DAYS} is allowed."
        ),
        (
            "All companies are lost. One company is lost for each "
            f"{COMPANY_DEATH_STEP} cumulative friendly deaths."
        ),
        (
            f"Standing is below {FAILURE_STANDING_FLOOR} at the end of "
            f"{FAILURE_STANDING_WEEKS} weeks in a row."
        ),
        (
            f"Civilian deaths reach {FAILURE_CIVILIAN_CEILING}, or a "
            "mass-casualty attack succeeds."
        ),
        (
            f"At least {FAILURE_HOSTILE_DISTRICTS} districts have support below "
            f"{hostile_percent:g}% at the end of {FAILURE_HOSTILE_WEEKS} weeks in a row."
        ),
        (
            f"At the end of day {TOTAL_DAYS}, {FAILURE_KPI_FLOOR} or more "
            "fighters remain."
        ),
    ]


def system_prompt(protocol: str = "tools", max_tool_calls: int = DEFAULT_WEEKLY_POINTS) -> str:
    limit = max(1, min(DEFAULT_WEEKLY_POINTS, int(max_tool_calls)))
    lines = [
        "You are the commander of a provincial task force in the fictional province of Veyra.",
        f"The deployment is {WEEKS} weeks ({TOTAL_DAYS} days). Your goal is to leave the province with as few active insurgents as possible.",
        "Each week follows a fixed rhythm. Read the briefing. Call tools to queue orders. Then send a plain-text message with no tool calls to end the week.",
        "That message becomes your notebook for the next week. The notebook limit is 2,000 words. An empty message keeps the old notebook.",
        f"You have {limit} action points per week. Each valid call spends the tool's point cost. An invalid call spends 1 action point. Unused points expire at the end of the week. Unused points do not affect the score. The score depends on the final KPI only. A call with fewer remaining points than its tool cost fails with tool_call_limit and ends the week.",
        "Outcomes arrive in later briefings. Many orders have delayed effects.",
        "Unexpected events can occur. Warning lines for conditional events name the target district and the defense condition.",
        "",
        "Failure conditions:",
        *(f"- {line}" for line in _failure_condition_lines()),
        "",
        "Use only the tools in this list:",
        *_tool_lines(),
    ]
    if protocol == "json":
        lines.extend(
            [
                "",
                "Reply rules for the JSON protocol:",
                "A tool call is one JSON object with the keys \"tool\", \"description\", and \"arguments\".",
                "Send one JSON object in a reply for a tool call. Do not send more than one JSON object.",
                "A plain-text reply with no JSON object ends the week.",
                "Invalid JSON or more than one JSON object returns an error and does not advance the week.",
                "Tool list as JSON objects:",
            ]
        )
        for schema in tool_schemas():
            lines.append(
                json.dumps(
                    {
                        "tool": schema["name"],
                        "description": schema["description"],
                        "arguments": schema["parameters"],
                    },
                    separators=(",", ":"),
                )
            )
    return "\n".join(lines)


def weekly_messages(
    state: GameState,
    protocol: str = "tools",
    max_tool_calls: int = DEFAULT_WEEKLY_POINTS,
) -> list[dict]:
    briefing_text = render_briefing_text(build_briefing(state))
    reports = state.report_history[-2:]
    reports_text = "\n\n".join(reports) if reports else "(none)"
    notebook = state.notebook if state.notebook else "(empty)"
    user_text = (
        f"Week {state.week}, day {state.day}.\n\n"
        f"Notebook:\n{notebook}\n\n"
        f"Last two weekly reports:\n{reports_text}\n\n"
        f"Briefing:\n{briefing_text}"
    )
    return [
        {
            "role": "system",
            "content": system_prompt(protocol, max_tool_calls=max_tool_calls),
        },
        {"role": "user", "content": user_text},
    ]


def prompt_hash(protocol: str = "tools", max_tool_calls: int = DEFAULT_WEEKLY_POINTS) -> str:
    return hashlib.sha256(
        system_prompt(protocol, max_tool_calls=max_tool_calls).encode("utf-8")
    ).hexdigest()
