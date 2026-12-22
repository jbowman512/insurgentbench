import type { HistoryRow, RunViewState } from "./types";

export const SERIES_KEYS = [
  "insurgents",
  "support",
  "standing",
  "friendly",
] as const;

export type TimelineSeries = (typeof SERIES_KEYS)[number];

export interface SeriesPoint {
  week: number;
  value: number;
}

export interface CompleteWeekReadout {
  status: "complete";
  week: number;
  dayStart: number;
  dayEnd: number;
  insurgents: number;
  /** Support mean in percent (0-100). */
  supportMean: number;
  civilianDeaths: number;
  friendlyDeaths: number;
  standing: number;
  budget: number;
  politicalCapital: number;
  toolCalls: number;
  rejectedCalls: number;
}

export interface InProgressWeekReadout {
  status: "in_progress";
  week: number;
  dayStart: number;
  day: number;
  daysLeft: number;
  toolCalls: number;
  rejectedCalls: number;
  budget: number | null;
  /** Support mean in percent (0-100). */
  supportMean: number | null;
}

export interface UpcomingWeekReadout {
  status: "upcoming";
  week: number;
}

export type WeekReadout =
  | CompleteWeekReadout
  | InProgressWeekReadout
  | UpcomingWeekReadout;

function numberOrNull(value: unknown): number | null {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return null;
  }
  return value;
}

function lastHistoryRow(history: HistoryRow[]): HistoryRow | null {
  if (history.length === 0) {
    return null;
  }
  let last = history[0];
  for (const row of history) {
    if (row.week > last.week) {
      last = row;
    }
  }
  return last;
}

export function seriesData(
  history: HistoryRow[],
  key: TimelineSeries,
): SeriesPoint[] {
  const rows = [...history].sort((a, b) => a.week - b.week);
  return rows.map((row) => {
    let value: number;
    if (key === "support") {
      value = row.support_mean * 100;
    } else if (key === "standing") {
      value = row.standing;
    } else if (key === "friendly") {
      value = row.friendly_deaths;
    } else {
      value = row.insurgents;
    }
    return { week: row.week, value };
  });
}

export function weekReadout(state: RunViewState, week: number): WeekReadout {
  const row = state.history.find((item) => item.week === week);
  if (row) {
    const counts = state.weekCounts[week] ?? { toolCalls: 0, rejected: 0 };
    return {
      status: "complete",
      week,
      dayStart: (week - 1) * 7 + 1,
      dayEnd: week * 7,
      insurgents: row.insurgents,
      supportMean: row.support_mean * 100,
      civilianDeaths: row.civilian_deaths,
      friendlyDeaths: row.friendly_deaths,
      standing: row.standing,
      budget: row.budget,
      politicalCapital: row.political_capital,
      toolCalls: counts.toolCalls,
      rejectedCalls: counts.rejected,
    };
  }

  if (state.activeWeek === week) {
    const dayStart = (week - 1) * 7 + 1;
    const day = state.activeDay ?? dayStart;
    const counts = state.weekCounts[week] ?? { toolCalls: 0, rejected: 0 };
    const kpi = state.latestState?.kpi;
    const lastRow = lastHistoryRow(state.history);
    const budget =
      numberOrNull(kpi?.budget) ?? numberOrNull(lastRow?.budget);
    const supportRaw =
      numberOrNull(kpi?.support_mean) ?? numberOrNull(lastRow?.support_mean);
    return {
      status: "in_progress",
      week,
      dayStart,
      day,
      daysLeft: Math.max(0, 84 - day),
      toolCalls: counts.toolCalls,
      rejectedCalls: counts.rejected,
      budget,
      supportMean: supportRaw === null ? null : supportRaw * 100,
    };
  }

  return { status: "upcoming", week };
}
