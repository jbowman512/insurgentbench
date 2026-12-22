import { expect, test } from "@playwright/test";

const run = { id: "fake__m1__seed-101", provider: "fake", model: "M1", model_slug: "m1", seed: 101, status: "active", label: "M1 (fake, seed 101)", transcript_file: "seed-101.jsonl", active: true, source: "official" };
const run2 = { ...run, id: "fake__m2__seed-102", model: "M2", model_slug: "m2", seed: 102, label: "M2 (fake, seed 102)", transcript_file: "seed-102.jsonl" };

function snapshot() {
  return {
    schema_version: 1, week: 6, day: 42,
    history: { week: 6, insurgents: 195, support_mean: 0.668, standing: 52.5, budget: 345000, political_capital: 80, civilian_deaths: 0, friendly_deaths: 3 },
    kpi: { insurgents_remaining: 195, percent_eliminated: 2.5, support_mean: 0.668, standing: 52.5, budget: 345000, political_capital: 80, companies_ready: 4, companies_total: 6, civilian_deaths: 0, friendly_deaths: 3 },
    stats: { civilian_deaths: 0, friendly_deaths: 3, attacks_total: 14, fighters_killed: 31, fighters_captured: 20, fighters_recruited: 20, fighters_demobilized: 19, aid_spent: 750000 },
    districts: Array.from({ length: 9 }, (_, i) => ({ id: `D${i + 1}`, name: i === 0 ? "Greyford" : `Sector ${i + 1}`, terrain: "rural", majority_group: "lowland", population: 20000, support: 0.7, police: 0.2, admin_presence: 0.5, economy: 45, isr_weeks: 0, checkpoint: false, wall: false, tribal_deal: "none", projects: [] })),
    cells: [{ id: "C05", network_id: "N2", district_id: "D1", strength: 16, mode: "dark" }],
    threats: [{ district_id: "D1", target_kind: "patrol_route", confidence: "moderate", text: "Threat: attack likely in D1 (Greyford) on patrol_route; confidence moderate." }],
    echo: ["Echo one", "Echo two"],
    notebook: "Hold D6.",
  };
}

function sseBody(runDescriptor: unknown, entries: unknown[]) {
  return [
    `event: run\ndata: ${JSON.stringify(runDescriptor)}\n\n`,
    `event: reset\ndata: {"reason":"initial"}\n\n`,
    ...entries.map((entry, index) => `event: entry\ndata: ${JSON.stringify({ seq: index + 1, entry })}\n\n`),
    `event: stream_end\ndata: {"reason":"finished"}\n\n`,
  ].join("");
}

test("timeline dock watcher smoke test", async ({ page }) => {
  const entries = [
    { type: "state_snapshot", ...snapshot() },
    { type: "message", role: "assistant", content: "Queue orders.", tool_calls: [{ id: "c1", name: "air_strike", arguments: { district: "D1", cell_id: "C05" } }], stop_reason: "tool_calls" },
    { type: "tool_result", week: 7, tool_call_id: "c1", name: "air_strike", arguments: { district: "D1", cell_id: "C05" }, result: { ok: true, expected_lag: "2 to 4 weeks" } },
    // Extra queued deploy_patrol entries make the Orders-filtered feed overflow
    // enough to trigger the 24-pixel Follow live scroll test.
    ...Array.from({ length: 18 }, (_, i) => {
      const callId = `c${i + 2}`;
      const args = { district: "D1", companies: 1, posture: "protect" };
      return [
        { type: "message", role: "assistant", content: `Queue patrol ${i}.`, tool_calls: [{ id: callId, name: "deploy_patrol", arguments: args }], stop_reason: "tool_calls" },
        { type: "tool_result", week: 7, tool_call_id: callId, name: "deploy_patrol", arguments: args, result: { ok: true, expected_lag: "1 week" } },
      ];
    }).flat(),
    ...Array.from({ length: 20 }, (_, i) => ({
      type: "message", role: "assistant", content: `Note ${i}`, tool_calls: [], stop_reason: "stop",
    })),
    { type: "message", role: "user", content: "Protocol error: bad JSON", tool_calls: [], stop_reason: null },
  ];
  await page.route(/\/api\/runs$/, (route) => route.fulfill({ json: { runs: [run, run2] } }));
  await page.route(/\/api\/runs\/[^/]+$/, (route) => {
    const current = route.request().url().includes("seed-102") ? run2 : run;
    return route.fulfill({ json: { run: current, latest_state: snapshot(), summary: null } });
  });
  await page.route(/\/api\/runs\/[^/]+\/stream$/, (route) => {
    const current = route.request().url().includes("seed-102") ? run2 : run;
    return route.fulfill({ headers: { "content-type": "text/event-stream" }, body: sseBody(current, entries) });
  });
  await page.goto("/");
  await expect(page.getByText("OBSERVER VIEW")).toBeVisible();
  await expect(page.locator(".district-card")).toHaveCount(9);
  await expect(page.getByText(/Conducted air strike/)).toBeVisible();
  await expect(page.locator(".district-card").getByText(/lying low/)).toBeVisible();
  await page.getByRole("button", { name: /Greyford/ }).click();
  await expect(page.getByTestId("selected-district")).toContainText("Greyford");
  await expect(
    page.getByTestId("selected-district").getByText(/lying low/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Support" }).click();
  await page.getByRole("button", { name: "W6" }).click();
  await expect(page.getByTestId("week-readout")).toContainText("WEEK 06");
  await page.getByRole("button", { name: "Errors" }).click();
  await expect(page.getByText(/Conducted air strike/)).toHaveCount(0);
  await expect(page.getByText(/Protocol error: bad JSON/)).toBeVisible();
  await page.getByRole("button", { name: "Orders" }).click();
  await expect(page.getByText(/Conducted air strike/)).toBeVisible();
  await page.getByTestId("activity-feed").evaluate((element) => {
    element.scrollTop = 0;
    element.dispatchEvent(new Event("scroll"));
  });
  await expect(page.getByRole("button", { name: "Follow live" })).toBeVisible();
  await page.getByRole("button", { name: "Follow live" }).click();
  await page.getByLabel("Run selector").selectOption(run2.id);
  await expect(page.getByTestId("run-label")).toContainText("M2");
});
