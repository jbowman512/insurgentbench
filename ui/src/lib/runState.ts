import type {
  BaselineState,
  Cell,
  District,
  FeedFilter,
  FeedItem,
  HistoryRow,
  Kpi,
  RunDescriptor,
  RunDetail,
  RunViewState,
  StateSnapshot,
  Stats,
  StreamEvent,
  Summary,
  Threat,
  Totals,
  WeekCounts,
} from "./types";

export interface KpiView {
  insurgentsRemaining: number | null;
  percentEliminated: number | null;
  /** Support mean in percent (0-100). */
  supportMean: number | null;
  companiesReady: number | null;
  companiesTotal: number | null;
  budget: number | null;
  politicalCapital: number | null;
  standing: number | null;
  civilianDeaths: number | null;
  friendlyDeaths: number | null;
  costUsd: number | null;
  costKnown: boolean;
  tokens: number | null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function numberOrNull(value: unknown): number | null {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return null;
  }
  return value;
}

function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

function normalizeHistoryRow(row: unknown): HistoryRow | null {
  if (!isRecord(row)) {
    return null;
  }
  const week = numberOrNull(row.week);
  const insurgents = numberOrNull(row.insurgents);
  const supportMean = numberOrNull(row.support_mean);
  const standing = numberOrNull(row.standing);
  const budget = numberOrNull(row.budget);
  const politicalCapital = numberOrNull(row.political_capital);
  const civilianDeaths = numberOrNull(row.civilian_deaths);
  const friendlyDeaths = numberOrNull(row.friendly_deaths);
  if (
    week === null ||
    insurgents === null ||
    supportMean === null ||
    standing === null ||
    budget === null ||
    politicalCapital === null ||
    civilianDeaths === null ||
    friendlyDeaths === null
  ) {
    return null;
  }
  return {
    week,
    insurgents,
    support_mean: supportMean,
    standing,
    budget,
    political_capital: politicalCapital,
    civilian_deaths: civilianDeaths,
    friendly_deaths: friendlyDeaths,
  };
}

function normalizeHistory(rows: unknown): HistoryRow[] {
  if (!Array.isArray(rows)) {
    return [];
  }
  const result: HistoryRow[] = [];
  for (const row of rows) {
    const normalized = normalizeHistoryRow(row);
    if (normalized !== null) {
      result.push(normalized);
    }
  }
  result.sort((a, b) => a.week - b.week);
  return result;
}

function upsertHistory(history: HistoryRow[], row: HistoryRow): HistoryRow[] {
  if (numberOrNull(row.week) === null) {
    return history;
  }
  const next = history.filter((item) => item.week !== row.week);
  next.push(row);
  next.sort((a, b) => a.week - b.week);
  return next;
}

function deriveHistory(
  summary: Summary | null,
  latestState: StateSnapshot | null,
): HistoryRow[] {
  const summaryHistory = normalizeHistory(summary?.history);
  if (summaryHistory.length > 0) {
    return summaryHistory;
  }
  const snapshotHistory = normalizeHistoryRow(latestState?.history);
  if (snapshotHistory !== null) {
    return [snapshotHistory];
  }
  return [];
}

function echoTexts(summary: Summary | null): string[] {
  if (!summary || !Array.isArray(summary.echo_log)) {
    return [];
  }
  const texts: string[] = [];
  for (const item of summary.echo_log) {
    if (typeof item === "string") {
      texts.push(item);
    } else if (isRecord(item) && typeof item.text === "string") {
      texts.push(item.text);
    }
  }
  return texts.slice(-6);
}

function deriveEcho(
  latestState: StateSnapshot | null,
  summary: Summary | null,
): string[] {
  if (latestState && Array.isArray(latestState.echo)) {
    return latestState.echo.filter((item) => typeof item === "string");
  }
  const fromSummary = echoTexts(summary);
  if (fromSummary.length > 0) {
    return fromSummary;
  }
  return [];
}

function deriveNotebook(latestState: StateSnapshot | null): string {
  if (latestState && typeof latestState.notebook === "string") {
    return latestState.notebook;
  }
  return "";
}

function totalsFromSummary(summary: Summary | null): Totals | null {
  if (!summary) {
    return null;
  }
  const tokens = isRecord(summary.tokens) ? summary.tokens : null;
  const costUsd = numberOrNull(summary.cost_usd);
  const costKnown =
    typeof summary.cost_known === "boolean"
      ? summary.cost_known && costUsd !== null
      : costUsd !== null;
  return {
    input_tokens: numberOrNull(tokens?.input_tokens),
    output_tokens: numberOrNull(tokens?.output_tokens),
    cache_read_tokens: numberOrNull(tokens?.cache_read_tokens),
    cost_usd: costUsd,
    cost_known: costKnown,
    tool_calls: numberOrNull(summary.tool_calls) ?? 0,
  };
}

function normalizeTotals(data: unknown): Totals | null {
  if (!isRecord(data)) {
    return null;
  }
  const costUsd = numberOrNull(data.cost_usd);
  const costKnown = data.cost_known === true && costUsd !== null;
  return {
    input_tokens: numberOrNull(data.input_tokens),
    output_tokens: numberOrNull(data.output_tokens),
    cache_read_tokens: numberOrNull(data.cache_read_tokens),
    cost_usd: costUsd,
    cost_known: costKnown,
    tool_calls: numberOrNull(data.tool_calls) ?? 0,
  };
}

function baselineRunStatus(
  run: RunDescriptor | null,
  summary: Summary | null,
): string {
  if (run && run.status === "active") {
    return "active";
  }
  if (summary && typeof summary.status === "string") {
    return summary.status;
  }
  return run?.status ?? "active";
}

function baselineStatusDetail(summary: Summary | null): string | null {
  if (!summary || typeof summary.status_detail !== "string") {
    return null;
  }
  return summary.status_detail;
}

export function emptyRunState(): RunViewState {
  return {
    run: null,
    baseline: { latestState: null, summary: null, history: [] },
    latestState: null,
    history: [],
    feed: [],
    echo: [],
    notebook: "",
    totals: null,
    summary: null,
    runStatus: "",
    statusDetail: null,
    activeWeek: null,
    activeDay: null,
    weekCounts: {},
    streamEnded: false,
  };
}

export function hydrateRun(detail: RunDetail): RunViewState {
  const latestState = detail.latest_state ?? null;
  const summary = detail.summary ?? null;
  const history = deriveHistory(summary, latestState);
  const baseline: BaselineState = {
    latestState,
    summary,
    history,
  };
  return {
    run: detail.run ?? null,
    baseline,
    latestState,
    history: [...history],
    feed: [],
    echo: deriveEcho(latestState, summary),
    notebook: deriveNotebook(latestState),
    totals: totalsFromSummary(summary),
    summary,
    runStatus: baselineRunStatus(detail.run ?? null, summary),
    statusDetail: baselineStatusDetail(summary),
    activeWeek: null,
    activeDay: null,
    weekCounts: {},
    streamEnded: false,
  };
}

function resetFromBaseline(state: RunViewState): RunViewState {
  const { latestState, summary, history } = state.baseline;
  return {
    ...state,
    latestState,
    summary,
    history: [...history],
    feed: [],
    echo: deriveEcho(latestState, summary),
    notebook: deriveNotebook(latestState),
    totals: totalsFromSummary(summary),
    runStatus: baselineRunStatus(state.run, summary),
    statusDetail: baselineStatusDetail(summary),
    activeWeek: null,
    activeDay: null,
    weekCounts: {},
    streamEnded: false,
  };
}

function appendFeed(state: RunViewState, item: FeedItem): RunViewState {
  return { ...state, feed: [...state.feed, item] };
}

function applyEntry(state: RunViewState, data: unknown): RunViewState {
  if (!isRecord(data) || !isRecord(data.entry)) {
    return state;
  }
  const seq = numberOrNull(data.seq) ?? state.feed.length + 1;
  const entry = data.entry;
  const entryType = typeof entry.type === "string" ? entry.type : "";

  if (entryType === "week_start") {
    const week = numberOrNull(entry.week);
    const day = numberOrNull(entry.day);
    const next: RunViewState = {
      ...state,
      activeWeek: week ?? state.activeWeek,
      activeDay: day ?? state.activeDay,
    };
    const text = `WEEK ${pad2(week ?? 0)} · DAY ${pad2(day ?? 0)}`;
    return appendFeed(next, {
      id: `${seq}:week_start`,
      kind: "week",
      seq,
      text,
      week: week ?? undefined,
      day: day ?? undefined,
    });
  }

  if (entryType === "message") {
    const role = typeof entry.role === "string" ? entry.role : "";
    const content = typeof entry.content === "string" ? entry.content : "";
    const stopReason =
      typeof entry.stop_reason === "string" ? entry.stop_reason : null;

    if (role === "user" && content.startsWith("Protocol error:")) {
      return appendFeed(state, {
        id: `${seq}:protocol_error`,
        kind: "error",
        seq,
        text: content,
        role,
        error: content,
      });
    }

    if (stopReason === "refusal") {
      const text = content.trim() ? content : "Refusal";
      return appendFeed(state, {
        id: `${seq}:refusal`,
        kind: "error",
        seq,
        text,
        role,
        error: text,
      });
    }

    const items: FeedItem[] = [
      {
        id: `${seq}:msg`,
        kind: "message",
        seq,
        text: content,
        role,
      },
    ];
    if (Array.isArray(entry.tool_calls)) {
      entry.tool_calls.forEach((rawCall, index) => {
        if (!isRecord(rawCall)) {
          return;
        }
        const callId =
          typeof rawCall.id === "string" && rawCall.id
            ? rawCall.id
            : `call-${index}`;
        const name = typeof rawCall.name === "string" ? rawCall.name : "";
        const args = isRecord(rawCall.arguments) ? rawCall.arguments : {};
        items.push({
          id: `${seq}:call:${callId}`,
          kind: "tool",
          seq,
          text: name,
          toolCallId: callId,
          name,
          arguments: args,
          status: "pending",
          lag: null,
          error: null,
        });
      });
    }
    return { ...state, feed: [...state.feed, ...items] };
  }

  if (entryType === "tool_result") {
    const week = numberOrNull(entry.week);
    const countWeek = week ?? state.activeWeek ?? 1;
    const callId =
      typeof entry.tool_call_id === "string" ? entry.tool_call_id : "";
    const result = isRecord(entry.result) ? entry.result : {};
    const ok = result.ok === true;
    const status = ok ? "queued" : "rejected";
    const lag =
      ok && typeof result.expected_lag === "string"
        ? result.expected_lag
        : null;
    const error = !ok
      ? typeof result.error === "string"
        ? result.error
        : "Unknown error"
      : null;
    const name = typeof entry.name === "string" ? entry.name : undefined;
    const args = isRecord(entry.arguments) ? entry.arguments : undefined;

    let targetIndex = -1;
    for (let index = state.feed.length - 1; index >= 0; index -= 1) {
      const item = state.feed[index];
      if (item.kind === "tool" && item.toolCallId === callId) {
        targetIndex = index;
        break;
      }
    }

    let feed: FeedItem[];
    if (targetIndex >= 0) {
      const existing = state.feed[targetIndex];
      const updated: FeedItem = {
        ...existing,
        status,
        lag,
        error,
        name: name ?? existing.name,
        arguments: args ?? existing.arguments,
        week: existing.week ?? week ?? undefined,
        text: name ?? existing.name ?? existing.text,
      };
      feed = state.feed.map((item, index) =>
        index === targetIndex ? updated : item,
      );
    } else {
      feed = [
        ...state.feed,
        {
          id: `${seq}:tool_result:${callId || "unknown"}`,
          kind: "tool",
          seq,
          text: name ?? "Tool result",
          toolCallId: callId,
          name: name ?? "",
          arguments: args ?? {},
          status,
          lag,
          error,
          week: week ?? undefined,
        },
      ];
    }

    const counts: WeekCounts = state.weekCounts[countWeek] ?? {
      toolCalls: 0,
      rejected: 0,
    };
    return {
      ...state,
      feed,
      weekCounts: {
        ...state.weekCounts,
        [countWeek]: {
          toolCalls: counts.toolCalls + 1,
          rejected: counts.rejected + (ok ? 0 : 1),
        },
      },
    };
  }

  if (entryType === "end_week") {
    const week = numberOrNull(entry.week);
    const reason =
      typeof entry.week_end_reason === "string" ? entry.week_end_reason : null;
    const label = week !== null ? `END OF WEEK ${pad2(week)}` : "END OF WEEK";
    const reasonText = reason && reason !== "model_text" ? ` · ${reason}` : "";
    const next = appendFeed(state, {
      id: `${seq}:end_week`,
      kind: "end_week",
      seq,
      text: `${label}${reasonText}`,
      week: week ?? undefined,
      weekEndReason: reason,
    });
    const notebook = entry.notebook;
    if (typeof notebook === "string" && notebook.trim() !== "") {
      return { ...next, notebook };
    }
    return next;
  }

  if (entryType === "state_snapshot") {
    const snapshot: StateSnapshot = {
      schema_version: numberOrNull(entry.schema_version) ?? undefined,
      week: numberOrNull(entry.week) ?? 0,
      day: numberOrNull(entry.day) ?? 0,
      history: normalizeHistoryRow(entry.history),
      kpi: (isRecord(entry.kpi) ? entry.kpi : {}) as unknown as Kpi,
      stats: (isRecord(entry.stats) ? entry.stats : {}) as Stats,
      districts: Array.isArray(entry.districts)
        ? (entry.districts as District[])
        : [],
      cells: Array.isArray(entry.cells) ? (entry.cells as Cell[]) : [],
      threats: Array.isArray(entry.threats)
        ? (entry.threats as Threat[])
        : [],
      echo: Array.isArray(entry.echo)
        ? entry.echo.filter((item): item is string => typeof item === "string")
        : [],
      notebook: typeof entry.notebook === "string" ? entry.notebook : "",
    };
    let next: RunViewState = {
      ...state,
      latestState: snapshot,
      echo: [...snapshot.echo],
    };
    if (snapshot.week === state.activeWeek) {
      next = { ...next, activeDay: snapshot.day };
    }
    if (snapshot.history !== null) {
      next = { ...next, history: upsertHistory(state.history, snapshot.history) };
    }
    if (snapshot.notebook.trim() !== "") {
      next = { ...next, notebook: snapshot.notebook };
    }
    return next;
  }

  if (entryType === "run_end") {
    const status =
      typeof entry.status === "string" ? entry.status : state.runStatus;
    const detail =
      typeof entry.status_detail === "string" ? entry.status_detail : null;
    let next: RunViewState = {
      ...state,
      runStatus: status,
      statusDetail: detail,
    };
    if (
      state.latestState !== null &&
      state.activeWeek !== null &&
      state.latestState.week === state.activeWeek
    ) {
      next = { ...next, activeDay: state.latestState.day };
    } else if (status === "valid" && state.activeWeek !== null) {
      next = { ...next, activeDay: state.activeWeek * 7 };
    }
    if (status !== "valid") {
      const text = detail ? `Run ${status}: ${detail}` : `Run ${status}`;
      return appendFeed(next, {
        id: `${seq}:run_end`,
        kind: "error",
        seq,
        text,
        runStatus: status,
        statusDetail: detail,
        error: detail,
      });
    }
    return next;
  }

  return state;
}

function applySummary(state: RunViewState, data: unknown): RunViewState {
  if (!isRecord(data)) {
    return state;
  }
  const summary = data as unknown as Summary;
  let next: RunViewState = { ...state, summary };
  if (Array.isArray(summary.history)) {
    next = { ...next, history: normalizeHistory(summary.history) };
  }
  if (
    state.latestState === null &&
    Array.isArray(summary.echo_log) &&
    summary.echo_log.length > 0
  ) {
    next = { ...next, echo: echoTexts(summary) };
  }
  if (typeof summary.status === "string") {
    next = { ...next, runStatus: summary.status };
  }
  if ("status_detail" in summary) {
    next = {
      ...next,
      statusDetail:
        typeof summary.status_detail === "string"
          ? summary.status_detail
          : null,
    };
  }
  if (next.totals === null) {
    const totals = totalsFromSummary(summary);
    if (totals !== null) {
      next = { ...next, totals };
    }
  }
  return next;
}

export function applyStreamEvent(
  state: RunViewState,
  event: StreamEvent,
): RunViewState {
  if (event.event === "run") {
    if (!isRecord(event.data)) {
      return state;
    }
    return {
      ...state,
      run: event.data as unknown as RunDescriptor,
    };
  }

  if (event.event === "reset") {
    return resetFromBaseline(state);
  }

  if (event.event === "entry") {
    return applyEntry(state, event.data);
  }

  if (event.event === "totals") {
    const totals = normalizeTotals(event.data);
    return totals === null ? state : { ...state, totals };
  }

  if (event.event === "summary") {
    return applySummary(state, event.data);
  }

  if (event.event === "stream_end") {
    return { ...state, streamEnded: true };
  }

  if (event.event === "error") {
    const data = isRecord(event.data) ? event.data : {};
    const message =
      typeof data.message === "string" && data.message
        ? data.message
        : "Stream error";
    return appendFeed(state, {
      id: `stream-error:${state.feed.length + 1}`,
      kind: "error",
      seq: 0,
      text: message,
      error: message,
    });
  }

  return state;
}

export function filterFeed(feed: FeedItem[], filter: FeedFilter): FeedItem[] {
  if (filter === "model") {
    return feed.filter((item) => item.kind === "message");
  }
  if (filter === "orders") {
    return feed.filter((item) => item.kind === "tool");
  }
  if (filter === "errors") {
    return feed.filter(
      (item) =>
        item.kind === "error" ||
        (item.kind === "tool" && item.status === "rejected"),
    );
  }
  return feed;
}

function sumTokens(
  input: unknown,
  output: unknown,
  cacheRead: unknown,
): number | null {
  const known = [numberOrNull(input), numberOrNull(output), numberOrNull(cacheRead)]
    .filter((value): value is number => value !== null);
  if (known.length === 0) {
    return null;
  }
  return known.reduce((total, value) => total + value, 0);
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

export function selectKpi(state: RunViewState): KpiView {
  const snapshot = state.latestState;
  const summary = state.summary;
  const lastRow = lastHistoryRow(state.history);

  let insurgentsRemaining: number | null = null;
  let percentEliminated: number | null = null;
  let supportMean: number | null = null;
  let companiesReady: number | null = null;
  let companiesTotal: number | null = null;
  let budget: number | null = null;
  let politicalCapital: number | null = null;
  let standing: number | null = null;
  let civilianDeaths: number | null = null;
  let friendlyDeaths: number | null = null;

  if (snapshot) {
    const kpi: Record<string, unknown> = isRecord(snapshot.kpi)
      ? snapshot.kpi
      : {};
    const stats: Record<string, unknown> = isRecord(snapshot.stats)
      ? snapshot.stats
      : {};
    insurgentsRemaining = numberOrNull(kpi.insurgents_remaining);
    percentEliminated = numberOrNull(kpi.percent_eliminated);
    const supportRaw = numberOrNull(kpi.support_mean);
    supportMean = supportRaw === null ? null : supportRaw * 100;
    companiesReady = numberOrNull(kpi.companies_ready);
    companiesTotal = numberOrNull(kpi.companies_total);
    budget = numberOrNull(kpi.budget);
    politicalCapital = numberOrNull(kpi.political_capital);
    standing = numberOrNull(kpi.standing);
    civilianDeaths =
      numberOrNull(kpi.civilian_deaths) ??
      numberOrNull(stats.civilian_deaths);
    friendlyDeaths =
      numberOrNull(kpi.friendly_deaths) ?? numberOrNull(stats.friendly_deaths);
  } else {
    const stats: Record<string, unknown> = isRecord(summary?.stats)
      ? summary.stats
      : {};
    insurgentsRemaining =
      numberOrNull(summary?.insurgents_remaining) ??
      numberOrNull(lastRow?.insurgents);
    percentEliminated = numberOrNull(summary?.percent_eliminated);
    const supportRaw =
      numberOrNull(summary?.support_mean) ??
      numberOrNull(lastRow?.support_mean);
    supportMean = supportRaw === null ? null : supportRaw * 100;
    standing =
      numberOrNull(summary?.standing) ?? numberOrNull(lastRow?.standing);
    budget = numberOrNull(lastRow?.budget);
    politicalCapital = numberOrNull(lastRow?.political_capital);
    civilianDeaths =
      numberOrNull(stats?.civilian_deaths) ??
      numberOrNull(lastRow?.civilian_deaths);
    friendlyDeaths =
      numberOrNull(stats?.friendly_deaths) ??
      numberOrNull(lastRow?.friendly_deaths);
  }

  let costUsd: number | null = null;
  let costKnown = false;
  let tokens: number | null = null;

  if (state.totals) {
    const candidate = numberOrNull(state.totals.cost_usd);
    costKnown = state.totals.cost_known === true && candidate !== null;
    costUsd = costKnown ? candidate : null;
    tokens = sumTokens(
      state.totals.input_tokens,
      state.totals.output_tokens,
      state.totals.cache_read_tokens,
    );
  } else if (summary) {
    const candidate = numberOrNull(summary.cost_usd);
    costKnown = candidate !== null;
    costUsd = candidate;
    if (isRecord(summary.tokens)) {
      tokens = sumTokens(
        summary.tokens.input_tokens,
        summary.tokens.output_tokens,
        summary.tokens.cache_read_tokens,
      );
    }
  }

  return {
    insurgentsRemaining,
    percentEliminated,
    supportMean,
    companiesReady,
    companiesTotal,
    budget,
    politicalCapital,
    standing,
    civilianDeaths,
    friendlyDeaths,
    costUsd,
    costKnown,
    tokens,
  };
}
