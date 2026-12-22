export interface RunDescriptor {
  id: string;
  provider: string;
  model: string;
  model_slug: string;
  seed: number;
  status: string;
  label: string;
  transcript_file: string;
  active: boolean;
  source: "official" | "community";
}

export interface RunDetail {
  run: RunDescriptor;
  latest_state: StateSnapshot | null;
  summary: Summary | null;
}

export interface HistoryRow {
  week: number;
  insurgents: number;
  support_mean: number;
  standing: number;
  budget: number;
  political_capital: number;
  civilian_deaths: number;
  friendly_deaths: number;
}

export interface Kpi {
  insurgents_remaining: number | null;
  percent_eliminated: number | null;
  support_mean: number | null;
  standing: number | null;
  budget: number | null;
  political_capital: number | null;
  companies_ready: number | null;
  companies_total: number | null;
  civilian_deaths: number | null;
  friendly_deaths: number | null;
}

export interface Stats {
  civilian_deaths?: number | null;
  friendly_deaths?: number | null;
  [key: string]: unknown;
}

export interface Project {
  kind: string;
  status: string;
  weeks_left: number;
}

export interface District {
  id: string;
  name: string | null;
  terrain: string | null;
  majority_group: string | null;
  population: number | null;
  support: number | null;
  police: number | null;
  admin_presence: number | null;
  economy: number | null;
  isr_weeks: number | null;
  checkpoint: boolean | null;
  wall: boolean | null;
  tribal_deal: string | null;
  projects: Project[] | null;
}

export interface Cell {
  id: string;
  network_id: string | null;
  district_id: string | null;
  strength: number | null;
  mode: string | null;
}

export interface Threat {
  district_id: string;
  target_kind: string;
  confidence: string;
  text: string;
}

export interface StateSnapshot {
  schema_version?: number;
  week: number;
  day: number;
  history: HistoryRow | null;
  kpi: Kpi;
  stats: Stats;
  districts: District[];
  cells: Cell[];
  threats: Threat[];
  echo: string[];
  notebook: string;
}

export interface Totals {
  input_tokens: number | null;
  output_tokens: number | null;
  cache_read_tokens: number | null;
  cost_usd: number | null;
  cost_known: boolean;
  tool_calls: number;
}

export interface Tokens {
  input_tokens: number | null;
  output_tokens: number | null;
  cache_read_tokens: number | null;
}

export interface EchoLogEntry {
  week?: number;
  day?: number;
  text: string;
}

export interface Summary {
  status: string;
  status_detail?: string | null;
  refusal_text?: string | null;
  insurgents_remaining?: number | null;
  percent_eliminated?: number | null;
  support_mean?: number | null;
  standing?: number | null;
  history?: (HistoryRow | null)[] | null;
  snapshots?: unknown[] | null;
  echo_log?: (EchoLogEntry | null)[] | null;
  stats?: Stats | null;
  cost_usd?: number | null;
  tokens?: Tokens | null;
  tool_calls?: number | null;
  settings?: Record<string, unknown> | null;
  transcript_file?: string | null;
  [key: string]: unknown;
}

export interface StreamEvent {
  event: string;
  data: unknown;
}

export type FeedFilter = "all" | "model" | "orders" | "errors";

export type ToolStatus = "pending" | "queued" | "rejected";

export type FeedItemKind = "week" | "message" | "tool" | "end_week" | "error";

export interface FeedItem {
  id: string;
  kind: FeedItemKind;
  seq: number;
  text: string;
  week?: number;
  day?: number;
  role?: string;
  toolCallId?: string;
  name?: string;
  arguments?: Record<string, unknown>;
  status?: ToolStatus;
  lag?: string | null;
  error?: string | null;
  weekEndReason?: string | null;
  runStatus?: string | null;
  statusDetail?: string | null;
}

export interface WeekCounts {
  toolCalls: number;
  rejected: number;
}

export interface BaselineState {
  latestState: StateSnapshot | null;
  summary: Summary | null;
  history: HistoryRow[];
}

export interface RunViewState {
  run: RunDescriptor | null;
  baseline: BaselineState;
  latestState: StateSnapshot | null;
  history: HistoryRow[];
  feed: FeedItem[];
  echo: string[];
  notebook: string;
  totals: Totals | null;
  summary: Summary | null;
  runStatus: string;
  statusDetail: string | null;
  activeWeek: number | null;
  activeDay: number | null;
  weekCounts: Record<number, WeekCounts>;
  streamEnded: boolean;
}
