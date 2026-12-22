import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const run = {
  id: "fake__m1__seed-101", provider: "fake", model: "M1", model_slug: "m1",
  seed: 101, status: "active", label: "M1 (fake, seed 101)",
  transcript_file: "seed-101.jsonl", active: true, source: "official",
};

const snapshot = {
  schema_version: 1, week: 1, day: 7,
  history: { week: 1, insurgents: 195, support_mean: 0.6, standing: 52, budget: 300000, political_capital: 40, civilian_deaths: 0, friendly_deaths: 1 },
  kpi: { insurgents_remaining: 195, percent_eliminated: 2.5, support_mean: 0.6, standing: 52, budget: 300000, political_capital: 40, companies_ready: 4, companies_total: 6, civilian_deaths: 0, friendly_deaths: 1 },
  stats: { civilian_deaths: 0, friendly_deaths: 1 },
  districts: [
    { id: "D1", name: "Greyford", terrain: "rural", majority_group: "lowland", population: 22000, support: 0.72, police: 0.2, admin_presence: 0.5, economy: 42, isr_weeks: 0, checkpoint: false, wall: false, tribal_deal: "none", projects: [{ kind: "seeds_tools", status: "active", weeks_left: 3 }] },
  ],
  cells: [{ id: "C01", network_id: "N1", district_id: "D1", strength: 20, mode: "dark" }],
  threats: [{ district_id: "D1", target_kind: "patrol_route", confidence: "moderate", text: "Threat: attack likely in D1 (Greyford) on patrol_route; confidence moderate." }],
  echo: ["Echo one"],
  notebook: "Hold D6.",
};

const sseBody = [
  `event: run\ndata: ${JSON.stringify(run)}\n\n`,
  `event: reset\ndata: {"reason":"initial"}\n\n`,
  `event: entry\ndata: ${JSON.stringify({ seq: 1, entry: { type: "state_snapshot", ...snapshot } })}\n\n`,
  `event: entry\ndata: ${JSON.stringify({ seq: 2, entry: { type: "message", role: "assistant", content: "Queue orders.", tool_calls: [{ id: "c1", name: "air_strike", arguments: { district: "D1", cell_id: "C01" } }], stop_reason: "tool_calls" } })}\n\n`,
  `event: entry\ndata: ${JSON.stringify({ seq: 3, entry: { type: "tool_result", week: 1, tool_call_id: "c1", name: "air_strike", arguments: { district: "D1", cell_id: "C01" }, result: { ok: false, error: "Cell C01 is not valid." } } })}\n\n`,
  `event: entry\ndata: ${JSON.stringify({ seq: 4, entry: { type: "run_end", status: "valid", status_detail: null } })}\n\n`,
  `event: stream_end\ndata: {"reason":"finished"}\n\n`,
].join("");

class FakeEventSource {
  listeners: Record<string, ((event: MessageEvent) => void)[]> = {};
  url: string;
  constructor(url: string) { this.url = url; setTimeout(() => this.emitBody(), 0); }
  addEventListener(name: string, fn: (event: MessageEvent) => void) { (this.listeners[name] ||= []).push(fn); }
  close() {}
  emitBody() {
    for (const chunk of sseBody.split("\n\n").filter(Boolean)) {
      const [eventLine, dataLine] = chunk.split("\n");
      const name = eventLine.slice("event: ".length);
      const data = dataLine.slice("data: ".length);
      for (const fn of this.listeners[name] ?? []) fn({ data } as MessageEvent);
    }
  }
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("renders the timeline dock and updates controls", async () => {
    vi.stubGlobal("EventSource", FakeEventSource as unknown as typeof EventSource);
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/runs")) return new Response(JSON.stringify({ runs: [run] }), { status: 200 });
      return new Response(JSON.stringify({ run, latest_state: snapshot, summary: null }), { status: 200 });
    }));
    render(<App />);
    await waitFor(() => expect(screen.getByText("OBSERVER VIEW")).toBeTruthy());
    await waitFor(() => expect(screen.getByRole("button", { name: /Greyford/ })).toBeTruthy());
    await waitFor(() => expect(screen.getByText(/Conducted air strike/)).toBeTruthy());
    const districtCard = screen.getByRole("button", { name: /Greyford/ });
    await waitFor(() => expect(within(districtCard).getByText(/lying low/)).toBeTruthy());
    expect(districtCard.textContent).toContain("seeds and tools");
    fireEvent.click(districtCard);
    const selectedDistrict = screen.getByTestId("selected-district");
    expect(selectedDistrict.textContent).toContain("Greyford");
    expect(selectedDistrict.textContent).toContain("seeds and tools");
    expect(selectedDistrict.textContent).not.toContain("seeds tools");
    expect(selectedDistrict.textContent).toContain("lying low");
    const selectedCellChip = within(selectedDistrict).getByTitle(/mode dark/);
    expect(selectedCellChip.textContent).toContain("lying low");
    expect(selectedCellChip.textContent).not.toContain("dark");
    fireEvent.click(screen.getByRole("button", { name: "Support" }));
    fireEvent.click(screen.getByRole("button", { name: "Errors" }));
    await waitFor(() => expect(screen.getByText("Conducted air strike")).toBeTruthy());
    await waitFor(() => expect(screen.getByText(/Cell C01 is not valid/)).toBeTruthy());

    expect(screen.getByTestId("selected-week-marker").getAttribute("data-week")).toBe("1");
    expect(screen.getByTestId("current-week-marker").getAttribute("data-week")).toBe("1");
    fireEvent.click(screen.getByRole("button", { name: "W6" }));
    expect(screen.getByTestId("selected-week-marker").getAttribute("data-week")).toBe("6");
    expect(screen.getByTestId("current-week-marker").getAttribute("data-week")).toBe("1");
    expect(screen.getByTestId("week-readout").textContent).toContain("WEEK 06");

    const feed = screen.getByTestId("activity-feed");
    Object.defineProperty(feed, "scrollHeight", { configurable: true, value: 900 });
    Object.defineProperty(feed, "clientHeight", { configurable: true, value: 300 });
    Object.defineProperty(feed, "scrollTop", { configurable: true, writable: true, value: 0 });
    fireEvent.scroll(feed);
    await waitFor(() => expect(screen.getByRole("button", { name: "Follow live" })).toBeTruthy());
    feed.scrollTop = 590;
    fireEvent.scroll(feed);
    await waitFor(() => expect(screen.queryByRole("button", { name: "Follow live" })).toBeNull());

    Object.defineProperty(feed, "scrollHeight", { configurable: true, value: 300 });
    feed.scrollTop = 0;
    fireEvent.scroll(feed);
    await waitFor(() => expect(screen.queryByRole("button", { name: "Follow live" })).toBeNull());
  });
});
