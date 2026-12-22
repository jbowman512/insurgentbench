import { describe, expect, it } from "vitest";
import { hydrateRun, applyStreamEvent } from "./runState";
import { seriesData, weekReadout } from "./timeline";

const run = {
  id: "fake__m1__seed-101", provider: "fake", model: "M1", model_slug: "m1",
  seed: 101, status: "active", label: "M1 (fake, seed 101)",
  transcript_file: "seed-101.jsonl", active: true, source: "official",
} as const;

function historyRow(week: number) {
  return {
    week,
    insurgents: 200 - week,
    support_mean: 0.4 + week / 100,
    standing: 50 + week,
    budget: 300000,
    political_capital: 40,
    civilian_deaths: 0,
    friendly_deaths: week > 4 ? 3 : 0,
  };
}

describe("timeline helpers", () => {
  it("maps history to series values", () => {
    const history = [historyRow(1), historyRow(2)];
    expect(seriesData(history, "insurgents")).toEqual([{ week: 1, value: 199 }, { week: 2, value: 198 }]);
    expect(seriesData(history, "support")[1].value).toBeCloseTo(42);
    expect(seriesData(history, "standing")[1].value).toBe(52);
    expect(seriesData(history, "friendly")[1].value).toBe(0);
  });

  it("skips malformed and partial history rows while keeping valid rows", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, {
      event: "summary",
      data: {
        status: "valid",
        history: [
          historyRow(1),
          { week: 2, insurgents: 198, support_mean: 0.42, standing: 52, budget: 300000, political_capital: 40, civilian_deaths: 0 },
          { ...historyRow(3), insurgents: Number.NaN },
          null,
          { ...historyRow(4), standing: "bad" },
          historyRow(5),
        ],
        echo_log: [],
        tokens: null,
        cost_usd: null,
        tool_calls: 0,
      },
    });
    expect(state.history.map((row) => row.week)).toEqual([1, 5]);
    expect(seriesData(state.history, "insurgents")).toEqual([
      { week: 1, value: 199 },
      { week: 5, value: 195 },
    ]);
    expect(weekReadout(state, 2)).toEqual({ status: "upcoming", week: 2 });
  });

  it("builds complete, in-progress, and upcoming readouts", () => {
    const history = Array.from({ length: 6 }, (_, i) => historyRow(i + 1));
    let state = hydrateRun({
      run,
      latest_state: null,
      summary: { status: "valid", history, echo_log: [], tokens: null, cost_usd: null, tool_calls: 0 },
    });
    state = applyStreamEvent(state, { event: "entry", data: { seq: 1, entry: { type: "week_start", week: 7, day: 43 } } });
    state = applyStreamEvent(state, { event: "entry", data: { seq: 2, entry: { type: "tool_result", week: 7, tool_call_id: "c1", result: { ok: true } } } });
    state = applyStreamEvent(state, { event: "entry", data: { seq: 3, entry: { type: "tool_result", week: 7, tool_call_id: "c2", result: { ok: false, error: "x" } } } });
    const complete = weekReadout(state, 6);
    expect(complete).toMatchObject({
      status: "complete", week: 6, dayStart: 36, dayEnd: 42, insurgents: 194, friendlyDeaths: 3, toolCalls: 0,
    });
    if (complete.status === "complete") {
      expect(complete.supportMean).toBeCloseTo(46);
    }
    const current = weekReadout(state, 7);
    expect(current).toMatchObject({
      status: "in_progress", week: 7, day: 43, daysLeft: 41, toolCalls: 2, rejectedCalls: 1,
    });
    if (current.status === "in_progress") {
      expect(current.supportMean).toBeCloseTo(46);
    }
    expect(weekReadout(state, 8)).toEqual({ status: "upcoming", week: 8 });
  });
});
