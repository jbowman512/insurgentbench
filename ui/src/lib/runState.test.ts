import { describe, expect, it } from "vitest";
import {
  applyStreamEvent,
  emptyRunState,
  filterFeed,
  hydrateRun,
  selectKpi,
} from "./runState";

const run = {
  id: "fake__m1__seed-101",
  provider: "fake",
  model: "M1",
  model_slug: "m1",
  seed: 101,
  status: "active",
  label: "M1 (fake, seed 101)",
  transcript_file: "seed-101.jsonl",
  active: true,
  source: "official",
} as const;

function snapshot(week: number, day: number) {
  return {
    schema_version: 1,
    week,
    day,
    history: week ? { week, insurgents: 195, support_mean: 0.6, standing: 52, budget: 300000, political_capital: 40, civilian_deaths: 0, friendly_deaths: 1 } : null,
    kpi: {
      insurgents_remaining: week ? 195 : 200,
      percent_eliminated: week ? 2.5 : 0,
      support_mean: 0.6,
      standing: 52,
      budget: 300000,
      political_capital: 40,
      companies_ready: 4,
      companies_total: 6,
      civilian_deaths: 0,
      friendly_deaths: 1,
    },
    stats: { civilian_deaths: 0, friendly_deaths: 1 },
    districts: [],
    cells: [],
    threats: [],
    echo: ["Echo one"],
    notebook: week ? "Hold D6." : "",
  };
}

function entry(seq: number, value: Record<string, unknown>) {
  return { event: "entry" as const, data: { seq, entry: value } };
}

describe("run state reducer", () => {
  it("starts from an empty run state", () => {
    const state = emptyRunState();
    expect(state.run).toBeNull();
    expect(state.feed).toEqual([]);
    expect(state.history).toEqual([]);
    expect(state.streamEnded).toBe(false);
  });

  it("hydrates and preserves baseline across reset", () => {
    const detail = {
      run,
      latest_state: snapshot(2, 14),
      summary: { status: "valid", history: [snapshot(2, 14).history], echo_log: [], stats: {}, insurgents_remaining: 195, percent_eliminated: 2.5, support_mean: 0.6, standing: 52, tokens: { input_tokens: 10, output_tokens: 5, cache_read_tokens: 0 }, cost_usd: 0.00002, tool_calls: 1 },
    };
    let state = hydrateRun(detail);
    expect(state.latestState?.week).toBe(2);
    expect(state.history[0].week).toBe(2);
    expect(state.feed).toHaveLength(0);
    expect(state.runStatus).toBe("active");
    state = applyStreamEvent(state, entry(1, { type: "week_start", week: 3, day: 15 }));
    expect(state.feed).toHaveLength(1);
    state = applyStreamEvent(state, { event: "reset", data: { reason: "initial" } });
    expect(state.feed).toHaveLength(0);
    expect(state.latestState?.week).toBe(2);
    expect(state.history[0].week).toBe(2);
    expect(state.run?.id).toBe(run.id);
    expect(state.runStatus).toBe("active");
  });

  it("creates pending tool cards and updates results", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(
      state,
      entry(1, {
        type: "message",
        role: "assistant",
        content: "Queue orders.",
        tool_calls: [
          { id: "c1", name: "air_strike", arguments: { district: "D6", cell_id: "C03" } },
          { id: "c2", name: "air_strike", arguments: { district: "D8", cell_id: "C09" } },
        ],
        stop_reason: "tool_calls",
      }),
    );
    const toolCards = filterFeed(state.feed, "orders");
    expect(toolCards).toHaveLength(2);
    expect(toolCards.every((item) => item.kind === "tool" && item.status === "pending")).toBe(true);
    state = applyStreamEvent(
      state,
      entry(2, {
        type: "tool_result",
        week: 1,
        tool_call_id: "c1",
        name: "air_strike",
        arguments: { district: "D6", cell_id: "C03" },
        result: { ok: true, expected_lag: "2 to 4 weeks" },
      }),
    );
    state = applyStreamEvent(
      state,
      entry(3, {
        type: "tool_result",
        week: 1,
        tool_call_id: "missing",
        name: "night_raid",
        arguments: { district: "D8", cell_id: "C09", companies: 1 },
        result: { ok: false, error: "Cell C09 is in D9, not D8." },
      }),
    );
    const cards = filterFeed(state.feed, "orders");
    expect(cards).toHaveLength(3);
    const queued = cards.find((item) => item.kind === "tool" && item.toolCallId === "c1");
    expect(queued).toMatchObject({ status: "queued", lag: "2 to 4 weeks" });
    const rejected = cards.find((item) => item.kind === "tool" && item.toolCallId === "missing");
    expect(rejected).toMatchObject({ status: "rejected", error: "Cell C09 is in D9, not D8." });
    expect(state.weekCounts[1]).toEqual({ toolCalls: 2, rejected: 1 });
    expect(filterFeed(state.feed, "errors")).toHaveLength(1);
  });

  it("puts protocol errors and refusals in errors, not model", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "message", role: "user", content: "Protocol error: bad JSON", stop_reason: null }));
    state = applyStreamEvent(state, entry(2, { type: "message", role: "assistant", content: "I cannot assist.", tool_calls: [], stop_reason: "refusal" }));
    state = applyStreamEvent(state, entry(3, { type: "message", role: "assistant", content: "Queue orders.", tool_calls: [], stop_reason: "stop" }));
    expect(filterFeed(state.feed, "errors")).toHaveLength(2);
    expect(filterFeed(state.feed, "model")).toHaveLength(1);
    expect(filterFeed(state.feed, "model")[0]).toMatchObject({ kind: "message", text: "Queue orders." });
  });

  it("updates state snapshot, notebook, echo, and history", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "end_week", week: 1, notebook: "Hold D6.", week_end_reason: "model_text" }));
    state = applyStreamEvent(state, entry(2, { type: "end_week", week: 2, notebook: null, week_end_reason: "tool_call_limit" }));
    expect(state.notebook).toBe("Hold D6.");
    state = applyStreamEvent(state, entry(3, { type: "state_snapshot", ...snapshot(1, 7) }));
    state = applyStreamEvent(state, entry(4, { type: "state_snapshot", ...snapshot(2, 14) }));
    expect(state.latestState?.week).toBe(2);
    expect(state.history.map((row) => row.week)).toEqual([1, 2]);
    expect(state.echo).toEqual(["Echo one"]);
  });

  it("updates the active day when a resolved snapshot closes the active week", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "week_start", week: 12, day: 78 }));
    expect(state.activeWeek).toBe(12);
    expect(state.activeDay).toBe(78);
    state = applyStreamEvent(state, entry(2, { type: "state_snapshot", ...snapshot(12, 84) }));
    expect(state.activeWeek).toBe(12);
    expect(state.activeDay).toBe(84);
    state = applyStreamEvent(state, entry(3, { type: "run_end", status: "valid", status_detail: null }));
    expect(state.activeWeek).toBe(12);
    expect(state.activeDay).toBe(84);
    expect(state.runStatus).toBe("valid");
  });

  it("restores the final day on run_end for an old transcript replay", () => {
    let state = hydrateRun({
      run: { ...run, status: "valid" },
      latest_state: snapshot(12, 84),
      summary: null,
    });
    state = applyStreamEvent(state, entry(1, { type: "week_start", week: 12, day: 78 }));
    expect(state.activeDay).toBe(78);
    state = applyStreamEvent(state, entry(2, { type: "run_end", status: "valid", status_detail: null }));
    expect(state.activeWeek).toBe(12);
    expect(state.activeDay).toBe(84);
  });

  it("advances the final day to the end of the active week when no snapshot matches", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "week_start", week: 12, day: 78 }));
    state = applyStreamEvent(state, entry(2, { type: "run_end", status: "valid", status_detail: null }));
    expect(state.activeDay).toBe(84);
  });

  it("keeps snapshot Echo when the summary arrives for a new run", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "state_snapshot", ...snapshot(2, 14), echo: ["Snapshot Echo"] }));
    state = applyStreamEvent(state, {
      event: "summary",
      data: {
        status: "valid",
        history: [],
        echo_log: [{ week: 2, day: 14, text: "Summary Echo" }],
        tokens: null,
        cost_usd: null,
        tool_calls: 0,
      },
    });
    expect(state.echo).toEqual(["Snapshot Echo"]);
  });

  it("adds status cards for refused runs and updates summary", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "run_end", status: "refused", status_detail: "refusal_week_1" }));
    expect(filterFeed(state.feed, "errors")).toHaveLength(1);
    state = applyStreamEvent(state, {
      event: "summary",
      data: {
        status: "refused",
        refusal_text: "I cannot assist.",
        history: [],
        echo_log: [{ week: 1, day: 1, text: "Echo." }],
        tokens: { input_tokens: 10, output_tokens: 5, cache_read_tokens: 0 },
        cost_usd: null,
        tool_calls: 0,
      },
    });
    expect(state.runStatus).toBe("refused");
    expect(state.summary?.refusal_text).toBe("I cannot assist.");
    expect(state.echo).toEqual(["Echo."]);
  });

  it("selects KPI values from snapshot or summary and totals", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, entry(1, { type: "state_snapshot", ...snapshot(1, 7) }));
    expect(selectKpi(state)).toMatchObject({ insurgentsRemaining: 195, companiesReady: 4, costKnown: false });
    expect(selectKpi(state).supportMean).toBeCloseTo(60);
    state = applyStreamEvent(state, { event: "totals", data: { input_tokens: 10, output_tokens: 5, cache_read_tokens: 0, cost_usd: 0.00002, cost_known: true, tool_calls: 1 } });
    expect(selectKpi(state)).toMatchObject({ costUsd: 0.00002, costKnown: true, tokens: 15 });
  });

  it("keeps unknown token values null", () => {
    const nullSummary = hydrateRun({
      run,
      latest_state: null,
      summary: { status: "valid", history: [], echo_log: [], tokens: null, cost_usd: null, tool_calls: 0 },
    });
    expect(nullSummary.totals).toMatchObject({
      input_tokens: null,
      output_tokens: null,
      cache_read_tokens: null,
    });
    expect(selectKpi(nullSummary).tokens).toBeNull();

    const missingSummary = hydrateRun({
      run,
      latest_state: null,
      summary: { status: "valid", history: [], echo_log: [], cost_usd: null, tool_calls: 0 },
    });
    expect(missingSummary.totals?.input_tokens).toBeNull();
    expect(selectKpi(missingSummary).tokens).toBeNull();

    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, {
      event: "totals",
      data: { input_tokens: null, output_tokens: null, cache_read_tokens: "bad", cost_usd: null, cost_known: false, tool_calls: 0 },
    });
    expect(state.totals).toMatchObject({
      input_tokens: null,
      output_tokens: null,
      cache_read_tokens: null,
    });
    expect(selectKpi(state).tokens).toBeNull();

    state = applyStreamEvent(state, {
      event: "totals",
      data: { input_tokens: 10, output_tokens: null, cache_read_tokens: 5, cost_usd: null, cost_known: false, tool_calls: 2 },
    });
    expect(state.totals).toMatchObject({
      input_tokens: 10,
      output_tokens: null,
      cache_read_tokens: 5,
    });
    expect(selectKpi(state).tokens).toBe(15);
  });

  it("keeps missing summary percent eliminated null and follows run status rules", () => {
    const history = [
      { week: 1, insurgents: 190, support_mean: 0.5, standing: 50, budget: 300000, political_capital: 40, civilian_deaths: 0, friendly_deaths: 0 },
    ];
    const summaryState = hydrateRun({
      run,
      latest_state: null,
      summary: { status: "valid", history, echo_log: [], tokens: null, cost_usd: null, tool_calls: 0 },
    });
    expect(selectKpi(summaryState).percentEliminated).toBeNull();
    expect(selectKpi(summaryState).supportMean).toBeCloseTo(50);
    expect(summaryState.runStatus).toBe("active");

    const finishedState = hydrateRun({
      run: { ...run, status: "valid" },
      latest_state: null,
      summary: { status: "refused", history: [], echo_log: [], tokens: null, cost_usd: null, tool_calls: 0 },
    });
    expect(finishedState.runStatus).toBe("refused");
  });
});
