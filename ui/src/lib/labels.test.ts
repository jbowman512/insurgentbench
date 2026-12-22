import { describe, expect, it } from "vitest";
import {
  formatKind,
  formatToolArgs,
  modeLabel,
  supportLabel,
  supportTone,
  toolLabel,
} from "./labels";

describe("tool labels", () => {
  it("maps all 20 tools", () => {
    const expected = {
      deploy_patrol: "Deployed patrol",
      cordon_and_search: "Conducted cordon and search",
      night_raid: "Conducted night raid",
      target_leader: "Targeted cell leader",
      air_strike: "Conducted air strike",
      assign_isr: "Assigned ISR",
      build_checkpoint: "Built checkpoint or wall",
      harsh_interrogation: "Conducted harsh interrogation",
      tribal_engagement: "Started tribal engagement",
      cerp_grant: "Funded CERP grant",
      prt_project: "Started PRT project",
      train_local_forces: "Started local force training",
      offer_amnesty: "Offered amnesty",
      information_operation: "Ran information operation",
      press_embed: "Embedded press",
      brief_legislature: "Briefed legislature",
      request_surge: "Requested surge",
      court_donors: "Courted donors",
      pressure_neighbor: "Pressured neighboring state",
      invite_observers: "Invited observers",
    };
    expect(Object.keys(expected)).toHaveLength(20);
    for (const [name, label] of Object.entries(expected)) {
      expect(toolLabel(name)).toBe(label);
    }
  });

  it("uses a fallback for unknown tools", () => {
    expect(toolLabel("custom_action")).toBe("Custom action");
  });

  it("does not resolve inherited object properties as tools", () => {
    expect(toolLabel("constructor")).toBe("Constructor");
    expect(toolLabel("toString")).toBe("ToString");
    expect(toolLabel("valueOf")).toBe("ValueOf");
    expect(toolLabel("hasOwnProperty")).toBe("HasOwnProperty");
  });

  it("formats human argument values", () => {
    const names = { D6: "Eastwatch", D8: "Ironbridge" };
    expect(formatToolArgs({ district: "D6", companies: 1, posture: "presence" }, names))
      .toBe("D6 Eastwatch · 1 · presence");
    expect(formatToolArgs({ district: "D8", project: "cash_for_work" }, names))
      .toBe("D8 Ironbridge · cash for work");
    expect(formatToolArgs({ project: "seeds_tools" })).toBe("seeds and tools");
  });

  it("does not resolve inherited object properties as district names", () => {
    expect(formatToolArgs({ district: "constructor" }, {})).toBe("constructor");
    expect(formatToolArgs({ district: "toString" }, {})).toBe("toString");
  });

  it("formats edge-case argument values", () => {
    expect(formatToolArgs({ note: null })).toBe("unknown");
    expect(formatToolArgs({ note: undefined })).toBe("unknown");
    expect(formatToolArgs({ count: 42, flag: false })).toBe("42 · false");
    expect(formatToolArgs({ obj: { a: 1 }, list: [1, "x"] })).toBe(
      '{"a":1} · [1,"x"]',
    );
    expect(formatToolArgs({ district: "D9" }, { D6: "Eastwatch" })).toBe("D9");
  });

  it("formats project kinds with human labels", () => {
    expect(formatKind("seeds_tools")).toBe("seeds and tools");
    expect(formatKind("cash_for_work")).toBe("cash for work");
    expect(formatKind("small_grant")).toBe("small grant");
  });

  it("maps cell modes", () => {
    expect(modeLabel("active")).toBe("active");
    expect(modeLabel("warned")).toBe("warned");
    expect(modeLabel("dark")).toBe("lying low");
    expect(modeLabel("other")).toBe("other");
    expect(modeLabel("constructor")).toBe("constructor");
    expect(modeLabel("toString")).toBe("toString");
  });

  it("maps support labels and tones", () => {
    expect(supportLabel(0.2)).toBe("hostile");
    expect(supportLabel(0.4)).toBe("wary");
    expect(supportLabel(0.55)).toBe("neutral");
    expect(supportLabel(0.7)).toBe("cooperative");
    expect(supportLabel(0.9)).toBe("loyal");
    expect(supportTone(0.4)).toBe("low");
    expect(supportTone(0.55)).toBe("mid");
    expect(supportTone(0.7)).toBe("good");
  });
});
