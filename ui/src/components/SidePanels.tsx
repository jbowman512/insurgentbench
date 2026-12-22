import type { ReactNode } from "react";
import {
  formatKind,
  modeLabel,
  supportLabel,
  supportTone,
} from "../lib/labels";
import { selectKpi } from "../lib/runState";
import { seriesData } from "../lib/timeline";
import type { District, RunViewState } from "../lib/types";

function formatNumber(
  value: number | null | undefined,
  options: Intl.NumberFormatOptions = {},
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return new Intl.NumberFormat("en-US", options).format(value);
}

function formatRatioPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return `${Math.round(value * 100)}%`;
}

function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return `${formatNumber(value, { maximumFractionDigits: 1 })}%`;
}

function formatBool(value: boolean | null | undefined): string {
  if (value === null || value === undefined) {
    return "unknown";
  }
  return value ? "yes" : "no";
}

function supportTextClass(tone: "low" | "mid" | "good"): string {
  if (tone === "low") {
    return "text-ops-red";
  }
  if (tone === "mid") {
    return "text-ops-amber";
  }
  return "text-ops-green";
}

function Sparkline({
  values,
  color = "var(--color-ops-amber)",
  fill = "rgba(231, 182, 90, 0.15)",
  height = 38,
}: {
  values: number[];
  color?: string;
  fill?: string;
  height?: number;
}) {
  const usable = values.filter((value) => Number.isFinite(value));
  if (usable.length === 0) {
    return (
      <div
        className="flex items-center text-[8px] text-ops-dim"
        style={{ height }}
      >
        No trend data.
      </div>
    );
  }
  const width = 240;
  const min = Math.min(...usable);
  const max = Math.max(...usable);
  const span = max - min || 1;
  const points = usable.map((value, index) => [
    4 + ((width - 8) * index) / Math.max(1, usable.length - 1),
    height - 5 - ((height - 10) * (value - min)) / span,
  ]);
  const line = points.map((point) => point.join(",")).join(" ");
  const area = `4,${height - 4} ${line} ${width - 4},${height - 4}`;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      width="100%"
      height={height}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <polygon points={area} fill={fill} />
      <polyline points={line} fill="none" stroke={color} strokeWidth="2" />
      {points.map((point, index) => (
        <circle
          key={index}
          cx={point[0]}
          cy={point[1]}
          r={index === points.length - 1 ? 3 : 1.8}
          fill={color}
        />
      ))}
    </svg>
  );
}

const STAT_FIELDS: { key: string; label: string; money?: boolean }[] = [
  { key: "attacks_total", label: "Attacks" },
  { key: "fighters_killed", label: "Killed" },
  { key: "fighters_captured", label: "Captured" },
  { key: "fighters_recruited", label: "Recruited" },
  { key: "fighters_demobilized", label: "Demobilized" },
  { key: "aid_spent", label: "Aid spent", money: true },
];

function formatStat(
  value: unknown,
  money: boolean | undefined,
): string {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "unknown";
  }
  if (money) {
    return `$${new Intl.NumberFormat("en-US", {
      maximumFractionDigits: 0,
    }).format(value)}`;
  }
  return formatNumber(value);
}

export function TelemetryPanel({ state }: { state: RunViewState }) {
  const kpi = selectKpi(state);
  const insurgentValues = seriesData(state.history, "insurgents").map(
    (point) => point.value,
  );
  const supportValues = seriesData(state.history, "support").map(
    (point) => point.value,
  );
  const lastWeek =
    state.history.length > 0
      ? Math.max(...state.history.map((row) => row.week))
      : null;
  const stats = state.latestState?.stats ?? {};

  return (
    <section className="flex shrink-0 flex-col border border-ops-line bg-ops-panel">
      <div className="flex items-center justify-between gap-2 border-b border-ops-line bg-ops-panel-2 px-2 py-1.5">
        <span className="text-[9px] font-bold tracking-[0.12em] text-[#c7d0bd]">
          CAMPAIGN TELEMETRY
        </span>
        <span className="border border-ops-line px-1 text-[8px] text-ops-dim">
          {lastWeek === null ? "NO HISTORY" : `W1–W${lastWeek}`}
        </span>
      </div>

      <div className="border-b border-dashed border-ops-line-2 px-2 pt-1.5 pb-1">
        <div className="flex items-baseline justify-between gap-2 text-[9px] text-ops-dim">
          <span>Insurgents remaining</span>
          <b className="text-[15px] text-ops-amber">
            {formatNumber(kpi.insurgentsRemaining)}
          </b>
        </div>
        <Sparkline values={insurgentValues} />
      </div>

      <div className="border-b border-dashed border-ops-line-2 px-2 pt-1.5 pb-1">
        <div className="flex items-baseline justify-between gap-2 text-[9px] text-ops-dim">
          <span>Mean population support</span>
          <b className="text-[15px] text-ops-green">
            {formatPercent(kpi.supportMean)}
          </b>
        </div>
        <Sparkline
          values={supportValues}
          color="var(--color-ops-green)"
          fill="rgba(139, 191, 106, 0.12)"
          height={34}
        />
      </div>

      <div className="grid grid-cols-3">
        {STAT_FIELDS.map((field, index) => (
          <div
            key={field.key}
            className={`px-2 py-1.5 ${
              (index + 1) % 3 !== 0 ? "border-r border-ops-line-2" : ""
            } border-b border-ops-line-2`}
          >
            <span className="block text-[7px] uppercase tracking-[0.08em] text-ops-dim">
              {field.label}
            </span>
            <b className="text-[11px] text-[#dfe5d7]">
              {formatStat(stats[field.key], field.money)}
            </b>
          </div>
        ))}
      </div>
    </section>
  );
}

function DetailCell({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="border border-ops-line-2 bg-[#141a12] px-1.5 py-1">
      <span className="block text-[7px] uppercase tracking-[0.08em] text-ops-dim">
        {label}
      </span>
      <b className="text-[10px] text-[#dfe5d7]">{children}</b>
    </div>
  );
}

export function SelectedDistrictPanel({
  state,
  selectedDistrictId,
}: {
  state: RunViewState;
  selectedDistrictId: string | null;
}) {
  const districts = [...(state.latestState?.districts ?? [])].sort((a, b) =>
    a.id.localeCompare(b.id),
  );
  const district: District | null =
    districts.find((item) => item.id === selectedDistrictId) ??
    districts[0] ??
    null;
  const cells = (state.latestState?.cells ?? []).filter(
    (cell) => district !== null && cell.district_id === district.id,
  );
  const threats = (state.latestState?.threats ?? []).filter(
    (threat) => district !== null && threat.district_id === district.id,
  );

  return (
    <section
      data-testid="selected-district"
      className="flex shrink-0 flex-col border border-ops-line bg-ops-panel"
    >
      <div className="flex items-center justify-between gap-2 border-b border-ops-line bg-ops-panel-2 px-2 py-1.5">
        <span className="text-[9px] font-bold tracking-[0.12em] text-[#c7d0bd]">
          DISTRICT FOCUS
        </span>
        <span className="border border-ops-amber/50 px-1 text-[8px] font-bold tracking-[0.06em] text-ops-amber">
          {district?.id ?? "—"}
        </span>
      </div>

      {district === null ? (
        <p className="px-2 py-2 text-[10px] text-ops-dim">
          No district selected.
        </p>
      ) : (
        <>
          <div className="px-2 pt-1.5">
            <div className="text-[14px] font-bold text-[#f0f2e9]">
              {district.name ?? "unknown"}
            </div>
            <div className="text-[8px] uppercase tracking-[0.06em] text-ops-dim">
              {district.terrain ?? "unknown"} ·{" "}
              {district.majority_group ?? "unknown"} · pop{" "}
              {formatNumber(district.population)}
            </div>
          </div>

          <div className="mx-2 my-1.5 grid grid-cols-2 gap-px border border-ops-line-2 bg-ops-line-2">
            <DetailCell label="Support">
              {district.support === null ? (
                "unknown"
              ) : (
                <span
                  className={supportTextClass(supportTone(district.support))}
                >
                  {supportLabel(district.support)} ·{" "}
                  {Math.round(district.support * 100)}%
                </span>
              )}
            </DetailCell>
            <DetailCell label="Police">
              {formatRatioPercent(district.police)}
            </DetailCell>
            <DetailCell label="Admin presence">
              {formatRatioPercent(district.admin_presence)}
            </DetailCell>
            <DetailCell label="Economy">
              {formatNumber(district.economy, { maximumFractionDigits: 0 })}
            </DetailCell>
            <DetailCell label="Tribal deal">
              {district.tribal_deal ?? "unknown"}
            </DetailCell>
            <DetailCell label="ISR">
              {district.isr_weeks === null
                ? "unknown"
                : district.isr_weeks === 0
                  ? "none"
                  : `${district.isr_weeks}w active`}
            </DetailCell>
            <DetailCell label="Checkpoint">
              {formatBool(district.checkpoint)}
            </DetailCell>
            <DetailCell label="Wall">{formatBool(district.wall)}</DetailCell>
          </div>

          <div className="flex flex-wrap items-center gap-1 px-2 pb-1.5">
            <span className="text-[7px] uppercase tracking-[0.08em] text-ops-dim">
              Projects:
            </span>
            {district.projects === null ? (
              <span className="text-[8px] text-ops-dim">unknown</span>
            ) : district.projects.length === 0 ? (
              <span className="text-[8px] text-ops-dim">none</span>
            ) : (
              district.projects.map((project, index) => (
                <span
                  key={`${project.kind}-${index}`}
                  title={`${project.status} · ${project.weeks_left}w left`}
                  className="border border-[#40503a] bg-[#192117] px-1 text-[8px] text-[#b7c3ac]"
                >
                  {formatKind(project.kind)}
                </span>
              ))
            )}
          </div>

          <div className="flex flex-wrap gap-1 px-2 pb-1.5">
            {cells.length === 0 ? (
              <span className="text-[8px] text-ops-dim">no known cells</span>
            ) : (
              cells.map((cell) => (
                <span
                  key={cell.id}
                  title={`${cell.id} · mode ${cell.mode ?? "unknown"} · strength ${
                    cell.strength ?? "unknown"
                  }`}
                  className="border border-[#40503a] bg-[#192117] px-1 text-[8px] text-[#b7c3ac]"
                >
                  {cell.id} · S{cell.strength ?? "unknown"} ·{" "}
                  {cell.mode ? modeLabel(cell.mode) : "unknown"}
                </span>
              ))
            )}
          </div>

          {threats.length > 0 && (
            <div className="mx-2 mb-1.5 border border-[#553328] bg-[#201612] px-2 py-1 text-[8px] leading-snug text-[#d5b6ae]">
              {threats.map((threat, index) => (
                <p key={`${threat.district_id}-${index}`} className="m-0">
                  <b className="text-[#ff9d91]">THREAT:</b> {threat.text}
                </p>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}

export function NotebookPanel({ notebook }: { notebook: string }) {
  const hasNotebook = notebook.trim() !== "";
  return (
    <section className="flex shrink-0 flex-col border border-ops-line bg-ops-panel">
      <div className="flex items-center justify-between gap-2 border-b border-ops-line bg-ops-panel-2 px-2 py-1.5">
        <span className="text-[9px] font-bold tracking-[0.12em] text-[#c7d0bd]">
          MODEL NOTEBOOK
        </span>
        <span className="border border-ops-line px-1 text-[8px] text-ops-dim">
          {hasNotebook ? "saved" : "empty"}
        </span>
      </div>
      {hasNotebook ? (
        <p className="whitespace-pre-wrap px-2 py-1.5 text-[9px] leading-relaxed text-[#c5cebb]">
          {notebook}
        </p>
      ) : (
        <p className="px-2 py-1.5 text-[9px] text-ops-dim">
          No notebook saved.
        </p>
      )}
    </section>
  );
}
