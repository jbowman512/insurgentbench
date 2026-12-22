import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TimelineDock } from "./TimelineDock";
import { hydrateRun } from "../lib/runState";
import type { RunDescriptor } from "../lib/types";

const run1: RunDescriptor = {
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

const run2: RunDescriptor = {
  ...run1,
  id: "fake__m2__seed-102",
  model: "M2",
  model_slug: "m2",
  seed: 102,
  label: "M2 (fake, seed 102)",
  transcript_file: "seed-102.jsonl",
};

function snapshot(week: number, day: number) {
  return {
    schema_version: 1,
    week,
    day,
    history: {
      week,
      insurgents: 195,
      support_mean: 0.6,
      standing: 52,
      budget: 300000,
      political_capital: 40,
      civilian_deaths: 0,
      friendly_deaths: 1,
    },
    kpi: {
      insurgents_remaining: 195,
      percent_eliminated: 2.5,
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
    echo: [],
    notebook: "",
  };
}

describe("TimelineDock", () => {
  it("resets the selected week when the run changes", () => {
    const state1 = hydrateRun({
      run: run1,
      latest_state: snapshot(6, 42),
      summary: null,
    });
    const state2 = hydrateRun({
      run: run2,
      latest_state: snapshot(2, 14),
      summary: null,
    });

    const { rerender } = render(<TimelineDock state={state1} />);
    expect(
      screen.getByTestId("selected-week-marker").getAttribute("data-week"),
    ).toBe("6");

    fireEvent.click(screen.getByRole("button", { name: "W9" }));
    expect(
      screen.getByTestId("selected-week-marker").getAttribute("data-week"),
    ).toBe("9");

    rerender(<TimelineDock state={state2} />);
    expect(
      screen.getByTestId("selected-week-marker").getAttribute("data-week"),
    ).toBe("2");
    expect(screen.getByTestId("week-readout").textContent).toContain("WEEK 02");
    expect(
      screen.getByRole("button", { name: "W2" }).getAttribute("aria-pressed"),
    ).toBe("true");

    fireEvent.click(screen.getByRole("button", { name: "W9" }));
    expect(
      screen.getByTestId("selected-week-marker").getAttribute("data-week"),
    ).toBe("9");
    rerender(<TimelineDock state={state2} />);
    expect(
      screen.getByTestId("selected-week-marker").getAttribute("data-week"),
    ).toBe("9");
  });
});
