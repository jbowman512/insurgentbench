import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ActivityFeed } from "./ActivityFeed";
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

describe("ActivityFeed", () => {
  it("uses a neutral treatment for pending tool cards and green for queued", () => {
    let state = hydrateRun({ run, latest_state: null, summary: null });
    state = applyStreamEvent(state, {
      event: "entry",
      data: {
        seq: 1,
        entry: {
          type: "message",
          role: "assistant",
          content: "Queue orders.",
          tool_calls: [
            { id: "c1", name: "air_strike", arguments: { district: "D1" } },
          ],
          stop_reason: "tool_calls",
        },
      },
    });

    const { rerender } = render(<ActivityFeed state={state} />);
    const pendingCard = screen
      .getByText("Conducted air strike")
      .closest("div[class*='border-l-']");
    expect(pendingCard).not.toBeNull();
    expect(pendingCard?.className).toContain("border-l-ops-line");
    expect(pendingCard?.className).not.toContain("border-l-ops-green");
    expect(pendingCard?.className).not.toContain("border-l-ops-red");
    expect(screen.getByText("pending")).toBeTruthy();

    state = applyStreamEvent(state, {
      event: "entry",
      data: {
        seq: 2,
        entry: {
          type: "tool_result",
          week: 1,
          tool_call_id: "c1",
          name: "air_strike",
          arguments: { district: "D1" },
          result: { ok: true, expected_lag: "1 week" },
        },
      },
    });
    rerender(<ActivityFeed state={state} />);
    const queuedCard = screen
      .getByText("Conducted air strike")
      .closest("div[class*='border-l-']");
    expect(queuedCard?.className).toContain("border-l-ops-green");
    expect(screen.getByText("queued")).toBeTruthy();
  });
});
