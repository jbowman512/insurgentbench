import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CommandBar } from "./CommandBar";
import { applyStreamEvent, hydrateRun } from "../lib/runState";
import type { RunDescriptor } from "../lib/types";

const run: RunDescriptor = {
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
};

describe("CommandBar", () => {
  afterEach(cleanup);

  it("shows week 12 and day 84 after the final resolved week", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, {
      event: "entry",
      data: { seq: 1, entry: { type: "week_start", week: 12, day: 78 } },
    });
    state = applyStreamEvent(state, {
      event: "entry",
      data: {
        seq: 2,
        entry: {
          type: "state_snapshot",
          schema_version: 1,
          week: 12,
          day: 84,
          history: {
            week: 12,
            insurgents: 195,
            support_mean: 0.6,
            standing: 52,
            budget: 300000,
            political_capital: 40,
            civilian_deaths: 0,
            friendly_deaths: 1,
          },
          kpi: {},
          stats: {},
          districts: [],
          cells: [],
          threats: [],
          echo: [],
          notebook: "",
        },
      },
    });
    state = applyStreamEvent(state, {
      event: "entry",
      data: { seq: 3, entry: { type: "run_end", status: "valid", status_detail: null } },
    });

    render(
      <CommandBar
        runs={[run]}
        run={run}
        selectedRunId={run.id}
        onSelectRun={() => {}}
        state={state}
        loading={false}
        error={null}
      />,
    );

    const header = screen.getByRole("banner");
    expect(header.textContent).toMatch(/WEEK\s*12\s*\/\s*12/);
    expect(header.textContent).toMatch(/DAY\s*84\s*\/\s*84/);
    expect(screen.getByText("AFTER ACTION")).toBeTruthy();
    expect(screen.getByText("FINAL RUN")).toBeTruthy();
  });

  it("shows week 12 and day 84 for an old transcript replay without snapshots", () => {
    let state = hydrateRun({
      run: { ...run, status: "valid" },
      latest_state: {
        schema_version: 1,
        week: 12,
        day: 84,
        history: null,
        kpi: {
          insurgents_remaining: null,
          percent_eliminated: null,
          support_mean: null,
          standing: null,
          budget: null,
          political_capital: null,
          companies_ready: null,
          companies_total: null,
          civilian_deaths: null,
          friendly_deaths: null,
        },
        stats: {},
        districts: [],
        cells: [],
        threats: [],
        echo: [],
        notebook: "",
      },
      summary: null,
    });
    state = applyStreamEvent(state, {
      event: "entry",
      data: { seq: 1, entry: { type: "week_start", week: 12, day: 78 } },
    });
    state = applyStreamEvent(state, {
      event: "entry",
      data: { seq: 2, entry: { type: "run_end", status: "valid", status_detail: null } },
    });

    render(
      <CommandBar
        runs={[run]}
        run={run}
        selectedRunId={run.id}
        onSelectRun={() => {}}
        state={state}
        loading={false}
        error={null}
      />,
    );

    const header = screen.getByRole("banner");
    expect(header.textContent).toMatch(/WEEK\s*12\s*\/\s*12/);
    expect(header.textContent).toMatch(/DAY\s*84\s*\/\s*84/);
  });
});
