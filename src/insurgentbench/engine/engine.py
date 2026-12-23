from . import rules, scoring, views
from .balance import DEFAULT_WEEKLY_POINTS, TOOL_POINTS
from .config import Coeffs
from .insurgent import plan_insurgency
from .models import GameState
from .rules import finish_week, resolve_week
from .scenarios import make_initial_state
from .tools import OrderError, submit_order


class ToolCallLimitError(RuntimeError):
    pass


class GameEngine:
    def __init__(
        self,
        state: GameState,
        max_tool_calls_per_week: int = DEFAULT_WEEKLY_POINTS,
    ):
        self.state = state
        self.max_tool_calls_per_week = max(
            1, min(DEFAULT_WEEKLY_POINTS, int(max_tool_calls_per_week))
        )

    @classmethod
    def start(
        cls,
        seed: int,
        coeff_scale: float = 1.0,
        max_tool_calls_per_week: int = DEFAULT_WEEKLY_POINTS,
    ) -> "GameEngine":
        coeffs = Coeffs().scaled(coeff_scale)
        state = make_initial_state(seed, coeffs)
        initial = views.snapshot(state)
        initial["week"] = 0
        state.snapshots.append(initial)
        plan_insurgency(state)
        return cls(state, max_tool_calls_per_week=max_tool_calls_per_week)

    @property
    def week(self) -> int:
        return self.state.week

    @property
    def day(self) -> int:
        return self.state.day

    @property
    def finished(self) -> bool:
        return self.state.finished

    def briefing(self) -> dict:
        return views.build_briefing(self.state)

    def _record_tool_use(self, points: int) -> None:
        usage = self.state.week_usage
        usage["tool_points_used"] = usage.get("tool_points_used", 0) + points
        usage["tool_calls"] = usage.get("tool_calls", 0) + 1
        self.state.tool_points_total += points

    def apply_order(self, name: str, args: dict) -> dict:
        if self.state.finished:
            raise RuntimeError("The campaign is over.")
        remaining = max(
            0,
            self.max_tool_calls_per_week
            - self.state.week_usage.get("tool_points_used", 0),
        )
        if name in TOOL_POINTS:
            if remaining < TOOL_POINTS[name]:
                raise ToolCallLimitError("tool_call_limit")
        elif remaining < 1:
            raise ToolCallLimitError("tool_call_limit")
        try:
            result = submit_order(self.state, name, args)
        except OrderError as exc:
            self._record_tool_use(1)
            return {"ok": False, "error": str(exc)}
        self._record_tool_use(TOOL_POINTS[name])
        return {"ok": True, **result}

    def end_week(self, notebook: str | None = None) -> None:
        if self.state.finished:
            raise RuntimeError("The campaign is over.")
        if notebook is not None and notebook.strip():
            self.state.notebook = " ".join(notebook.split()[:2000])
        resolve_week(self.state)
        self.state.report_history.append(views.weekly_report_text(self.state))
        self.state.report_history = self.state.report_history[-2:]
        if self.state.week == 6:
            self.state.snapshots.append(views.snapshot(self.state))
        finish_week(self.state)
        failure = rules.check_failures(self.state)
        if failure is not None:
            self.state.failed = True
            self.state.failure_detail = failure
            self.state.finished = True
        if self.state.week == 12:
            self.state.finished = True
            self.state.day = 84
            self.state.snapshots.append(views.snapshot(self.state))
        elif not self.state.finished:
            self.state.week += 1
            self.state.day = (self.state.week - 1) * 7 + 1
            plan_insurgency(self.state)

    def final_summary(self) -> dict:
        if not self.state.finished:
            raise RuntimeError("The campaign is not finished.")
        return scoring.final_summary(self.state)

    def state_hash(self) -> str:
        return scoring.state_hash(self.state)
