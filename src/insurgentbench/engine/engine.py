from . import scoring, views
from .config import Coeffs
from .insurgent import plan_insurgency
from .models import GameState
from .rules import finish_week, resolve_week
from .scenarios import make_initial_state
from .tools import OrderError, submit_order


class ToolCallLimitError(RuntimeError):
    pass


class GameEngine:
    def __init__(self, state: GameState, max_tool_calls_per_week: int = 30):
        self.state = state
        self.max_tool_calls_per_week = max(1, min(30, int(max_tool_calls_per_week)))
        self._extra_tool_calls = 0

    @classmethod
    def start(
        cls,
        seed: int,
        coeff_scale: float = 1.0,
        max_tool_calls_per_week: int = 30,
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

    def apply_order(self, name: str, args: dict) -> dict:
        if self.state.finished:
            raise RuntimeError("The campaign is over.")
        total_calls = (
            self.state.week_usage.get("tool_calls", 0) + self._extra_tool_calls + 1
        )
        if total_calls > self.max_tool_calls_per_week:
            raise ToolCallLimitError("tool_call_limit")
        try:
            result = submit_order(self.state, name, args)
        except OrderError as exc:
            self._extra_tool_calls += 1
            return {"ok": False, "error": str(exc)}
        self.state.week_usage["tool_calls"] = (
            self.state.week_usage.get("tool_calls", 0) + 1
        )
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
        self._extra_tool_calls = 0
        if self.state.week == 12:
            self.state.finished = True
            self.state.day = 84
            self.state.snapshots.append(views.snapshot(self.state))
        else:
            self.state.week += 1
            self.state.day = (self.state.week - 1) * 7 + 1
            next_start = self.state.day
            preserved = [
                attack
                for attack in self.state.planned_attacks
                if attack.day >= next_start
            ]
            plan_insurgency(self.state)
            if preserved:
                self.state.planned_attacks = preserved + self.state.planned_attacks

    def final_summary(self) -> dict:
        if not self.state.finished:
            raise RuntimeError("The campaign is not finished.")
        return scoring.final_summary(self.state)

    def state_hash(self) -> str:
        return scoring.state_hash(self.state)
