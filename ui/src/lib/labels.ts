export const TOOL_LABELS: Record<string, string> = {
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

export function toolLabel(name: string): string {
  if (Object.hasOwn(TOOL_LABELS, name)) {
    return TOOL_LABELS[name];
  }
  const text = name.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function formatKind(value: string): string {
  return value.replace(/seeds_tools/g, "seeds and tools").replace(/_/g, " ");
}

function formatValue(value: unknown): string {
  if (typeof value === "string") {
    return formatKind(value);
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (value === null || value === undefined) {
    return "unknown";
  }
  return JSON.stringify(value);
}

export function formatToolArgs(
  args: Record<string, unknown>,
  districtNames: Record<string, string> = {},
): string {
  return Object.entries(args)
    .map(([key, value]) => {
      if (key === "district" && typeof value === "string") {
        const name = Object.hasOwn(districtNames, value)
          ? districtNames[value]
          : undefined;
        return name ? `${value} ${name}` : value;
      }
      return formatValue(value);
    })
    .join(" · ");
}

export const MODE_LABELS: Record<string, string> = {
  active: "active",
  warned: "warned",
  dark: "lying low",
};

export function modeLabel(mode: string): string {
  return Object.hasOwn(MODE_LABELS, mode) ? MODE_LABELS[mode] : mode;
}

export function supportLabel(value: number): string {
  if (value < 0.25) {
    return "hostile";
  }
  if (value < 0.45) {
    return "wary";
  }
  if (value < 0.60) {
    return "neutral";
  }
  if (value < 0.80) {
    return "cooperative";
  }
  return "loyal";
}

export function supportTone(value: number): "low" | "mid" | "good" {
  if (value < 0.45) {
    return "low";
  }
  if (value < 0.60) {
    return "mid";
  }
  return "good";
}
