import { useState } from "react";
import { seriesData, weekReadout } from "../lib/timeline";
import type { TimelineSeries, WeekReadout } from "../lib/timeline";
import type { RunViewState } from "../lib/types";

const SERIES_TABS: { key: TimelineSeries; label: string }[] = [
  { key: "insurgents", label: "Insurgents" },
  { key: "support", label: "Support" },
  { key: "standing", label: "Standing" },
  { key: "friendly", label: "Friendly deaths" },
];

const SERIES_COLORS: Record<TimelineSeries, string> = {
  insurgents: "var(--color-ops-amber)",
  support: "var(--color-ops-green)",
  standing: "#c3d1b3",
  friendly: "var(--color-ops-red)",
};

const WEEKS = Array.from({ length: 12 }, (_, index) => index + 1);

function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

function formatNumber(
  value: number | null | undefined,
  options: Intl.NumberFormatOptions = {},
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return new Intl.NumberFormat("en-US", options).format(value);
}

function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return `${formatNumber(value, { maximumFractionDigits: 1 })}%`;
}

function formatBudget(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return `$${formatNumber(value, { maximumFractionDigits: 0 })}`;
}

function formatAxisValue(value: number, series: TimelineSeries): string {
  if (series === "support") {
    return `${formatNumber(value, { maximumFractionDigits: 0 })}%`;
  }
  return formatNumber(value, { maximumFractionDigits: 1 });
}

function currentWeekFor(state: RunViewState): number {
  if (state.activeWeek !== null) {
    return Math.min(12, Math.max(1, state.activeWeek));
  }
  if (state.latestState && state.latestState.week > 0) {
    return Math.min(12, Math.max(1, state.latestState.week));
  }
  const weeks = state.history.map((row) => row.week);
  if (weeks.length > 0) {
    return Math.min(12, Math.max(1, Math.max(...weeks)));
  }
  return 1;
}

const WIDTH = 640;
const HEIGHT = 170;
const PAD = { left: 46, right: 12, top: 12, bottom: 20 };
const PLOT_WIDTH = WIDTH - PAD.left - PAD.right;
const PLOT_HEIGHT = HEIGHT - PAD.top - PAD.bottom;

function xForWeek(week: number): number {
  return PAD.left + ((week - 1) / 11) * PLOT_WIDTH;
}

function readoutStatusLabel(readout: WeekReadout): string {
  if (readout.status === "complete") {
    return "COMPLETE";
  }
  if (readout.status === "in_progress") {
    return "IN PROGRESS";
  }
  return "UPCOMING";
}

function readoutStatusClass(readout: WeekReadout): string {
  if (readout.status === "complete") {
    return "border-ops-green/60 bg-ops-green/10 text-ops-green";
  }
  if (readout.status === "in_progress") {
    return "border-ops-amber/60 bg-ops-amber-bg text-ops-amber";
  }
  return "border-ops-line bg-ops-deep text-ops-dim";
}

function ReadoutRow({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-baseline justify-between gap-2 border-b border-dashed border-ops-line-2 py-0.5 last:border-b-0">
      <dt className="text-[8px] uppercase tracking-[0.06em] text-ops-dim">
        {label}
      </dt>
      <dd className="text-right text-[10px] text-[#dfe5d7]">{value}</dd>
    </div>
  );
}

function WeekReadoutView({ state, week }: { state: RunViewState; week: number }) {
  const readout = weekReadout(state, week);
  return (
    <section
      data-testid="week-readout"
      className="flex min-h-0 flex-col border border-ops-line bg-ops-panel"
    >
      <div className="flex items-center justify-between gap-2 border-b border-ops-line bg-ops-panel-2 px-2 py-1">
        <span className="text-[11px] font-bold tracking-[0.1em] text-ops-amber">
          WEEK {pad2(readout.week)}
        </span>
        <span
          className={`border px-1.5 py-0.5 text-[8px] font-bold tracking-[0.08em] ${readoutStatusClass(
            readout,
          )}`}
        >
          {readoutStatusLabel(readout)}
        </span>
      </div>

      {readout.status === "complete" && (
        <dl className="grid grid-cols-1 gap-x-2 px-2 py-1 sm:grid-cols-2">
          <ReadoutRow
            label="Days"
            value={`${readout.dayStart}–${readout.dayEnd}`}
          />
          <ReadoutRow
            label="Insurgents remaining"
            value={formatNumber(readout.insurgents)}
          />
          <ReadoutRow
            label="Support mean"
            value={formatPercent(readout.supportMean)}
          />
          <ReadoutRow
            label="Civilian deaths"
            value={formatNumber(readout.civilianDeaths)}
          />
          <ReadoutRow
            label="Friendly deaths"
            value={formatNumber(readout.friendlyDeaths)}
          />
          <ReadoutRow
            label="Standing"
            value={formatNumber(readout.standing)}
          />
          <ReadoutRow label="Budget" value={formatBudget(readout.budget)} />
          <ReadoutRow
            label="Political capital"
            value={formatNumber(readout.politicalCapital)}
          />
          <ReadoutRow
            label="Tool calls"
            value={formatNumber(readout.toolCalls)}
          />
          <ReadoutRow
            label="Rejected calls"
            value={formatNumber(readout.rejectedCalls)}
          />
        </dl>
      )}

      {readout.status === "in_progress" && (
        <dl className="grid grid-cols-1 gap-x-2 px-2 py-1 sm:grid-cols-2">
          <ReadoutRow label="Day" value={formatNumber(readout.day)} />
          <ReadoutRow
            label="Days left"
            value={formatNumber(readout.daysLeft)}
          />
          <ReadoutRow
            label="Tool calls"
            value={formatNumber(readout.toolCalls)}
          />
          <ReadoutRow
            label="Rejected calls"
            value={formatNumber(readout.rejectedCalls)}
          />
          <ReadoutRow label="Budget" value={formatBudget(readout.budget)} />
          <ReadoutRow
            label="Support mean"
            value={formatPercent(readout.supportMean)}
          />
        </dl>
      )}

      {readout.status === "upcoming" && (
        <p className="px-2 py-2 text-[10px] text-ops-dim">No data yet.</p>
      )}
    </section>
  );
}

export function TimelineDock({ state }: { state: RunViewState }) {
  const [series, setSeries] = useState<TimelineSeries>("insurgents");
  const [selection, setSelection] = useState<{
    runId: string | null;
    week: number;
  } | null>(null);
  const runId = state.run?.id ?? null;

  const currentWeek = currentWeekFor(state);
  const selectedWeek =
    selection !== null && selection.runId === runId ? selection.week : null;
  const effectiveWeek = selectedWeek ?? currentWeek;
  const seriesLabel =
    SERIES_TABS.find((tab) => tab.key === series)?.label ?? series;
  const color = SERIES_COLORS[series];

  const points = seriesData(state.history, series).filter(
    (point) =>
      point.week >= 1 &&
      point.week <= 12 &&
      Number.isFinite(point.week) &&
      Number.isFinite(point.value),
  );

  const values = points.map((point) => point.value);
  let yMin = 0;
  let yMax = 100;
  if (values.length > 0) {
    const rawMin = Math.min(...values);
    const rawMax = Math.max(...values);
    const pad =
      rawMax === rawMin
        ? Math.max(1, Math.abs(rawMax) * 0.1)
        : (rawMax - rawMin) * 0.15;
    yMin = Math.max(0, rawMin - pad);
    yMax = rawMax + pad;
    if (series === "support") {
      yMax = Math.min(100, yMax);
    }
    if (yMax <= yMin) {
      yMax = yMin + 1;
    }
  }

  const yFor = (value: number): number =>
    PAD.top +
    PLOT_HEIGHT -
    ((value - yMin) / (yMax - yMin)) * PLOT_HEIGHT;

  const gridTicks = Array.from({ length: 4 }, (_, index) => {
    const ratio = index / 3;
    return {
      y: PAD.top + PLOT_HEIGHT * ratio,
      value: yMax - (yMax - yMin) * ratio,
    };
  });

  const polylinePoints = points
    .map((point) => `${xForWeek(point.week)},${yFor(point.value)}`)
    .join(" ");

  const currentPoint = points.find((point) => point.week === currentWeek);
  const currentMarkerY = currentPoint
    ? yFor(currentPoint.value)
    : PAD.top + PLOT_HEIGHT;
  const selectedPoint = points.find((point) => point.week === effectiveWeek);
  const selectedMarkerY = selectedPoint
    ? yFor(selectedPoint.value)
    : PAD.top + PLOT_HEIGHT;

  const futureStartX =
    currentWeek < 12 ? xForWeek(currentWeek + 0.5) : null;

  const echoEntries = state.echo.slice(-6);

  return (
    <footer className="shrink-0 border-t border-ops-line bg-ops-panel p-2">
      <div className="grid gap-2 min-[1200px]:grid-cols-[minmax(0,1.6fr)_minmax(240px,0.9fr)_minmax(220px,0.8fr)]">
        <section className="flex min-w-0 flex-col border border-ops-line bg-ops-deep">
          <div className="flex flex-wrap items-center justify-between gap-1.5 border-b border-ops-line bg-ops-panel-2 px-2 py-1">
            <span className="text-[9px] font-bold tracking-[0.12em] text-[#c7d0bd]">
              CAMPAIGN TIMELINE
            </span>
            <div
              role="group"
              aria-label="Timeline series"
              className="flex flex-wrap items-center gap-1"
            >
              {SERIES_TABS.map((tab) => {
                const active = series === tab.key;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSeries(tab.key)}
                    className={
                      active
                        ? "border border-ops-amber bg-ops-amber px-1.5 py-0.5 text-[8px] font-bold text-[#171a12]"
                        : "border border-ops-line bg-ops-panel px-1.5 py-0.5 text-[8px] text-ops-dim hover:border-ops-amber hover:text-ops-text"
                    }
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="px-1.5 pt-1.5">
            <svg
              viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
              className="block w-full"
              role="img"
              aria-label={`Campaign timeline for ${seriesLabel}`}
            >
              {futureStartX !== null && (
                <rect
                  x={futureStartX}
                  y={PAD.top}
                  width={Math.max(0, WIDTH - PAD.right - futureStartX)}
                  height={PLOT_HEIGHT}
                  fill="var(--color-ops-panel-2)"
                  opacity="0.75"
                />
              )}

              {gridTicks.map((tick, index) => (
                <g key={index}>
                  <line
                    x1={PAD.left}
                    x2={WIDTH - PAD.right}
                    y1={tick.y}
                    y2={tick.y}
                    stroke="var(--color-ops-line)"
                    strokeWidth="1"
                    opacity="0.65"
                  />
                  <text
                    x={PAD.left - 6}
                    y={tick.y + 3}
                    textAnchor="end"
                    fill="var(--color-ops-dim)"
                    fontSize="9"
                    fontFamily="monospace"
                  >
                    {formatAxisValue(tick.value, series)}
                  </text>
                </g>
              ))}

              <line
                x1={PAD.left}
                x2={WIDTH - PAD.right}
                y1={PAD.top + PLOT_HEIGHT}
                y2={PAD.top + PLOT_HEIGHT}
                stroke="var(--color-ops-line)"
                strokeWidth="1"
              />

              {points.length > 1 && (
                <polyline
                  points={polylinePoints}
                  fill="none"
                  stroke={color}
                  strokeWidth="2"
                />
              )}

              {points.map((point) => (
                <circle
                  key={point.week}
                  cx={xForWeek(point.week)}
                  cy={yFor(point.value)}
                  r="2.4"
                  fill={color}
                />
              ))}

              <g
                data-testid="selected-week-marker"
                data-week={effectiveWeek}
              >
                <line
                  x1={xForWeek(effectiveWeek)}
                  x2={xForWeek(effectiveWeek)}
                  y1={PAD.top}
                  y2={PAD.top + PLOT_HEIGHT}
                  stroke="var(--color-ops-text)"
                  strokeWidth="1"
                  opacity="0.6"
                />
                <circle
                  cx={xForWeek(effectiveWeek)}
                  cy={selectedMarkerY}
                  r="5"
                  fill="none"
                  stroke="var(--color-ops-text)"
                  strokeWidth="1.6"
                />
              </g>
              <g data-testid="current-week-marker" data-week={currentWeek}>
                <line
                  x1={xForWeek(currentWeek)}
                  x2={xForWeek(currentWeek)}
                  y1={PAD.top}
                  y2={PAD.top + PLOT_HEIGHT}
                  stroke="var(--color-ops-amber)"
                  strokeWidth="1"
                  strokeDasharray="4 3"
                />
                <circle
                  cx={xForWeek(currentWeek)}
                  cy={currentMarkerY}
                  r="3.6"
                  fill="var(--color-ops-amber)"
                  stroke="var(--color-ops-deep)"
                  strokeWidth="1.5"
                />
              </g>
            </svg>
          </div>

          <div className="grid grid-cols-12 gap-0.5 px-2 pb-1.5 pl-[8%] pr-[3%]">
            {WEEKS.map((week) => {
              const active = effectiveWeek === week;
              return (
                <button
                  key={week}
                  type="button"
                  aria-label={`W${week}`}
                  aria-pressed={active}
                  onClick={() => setSelection({ runId, week })}
                  className={
                    active
                      ? "border border-ops-amber bg-ops-amber px-0.5 py-0.5 text-[8px] font-bold text-[#171a12]"
                      : "border border-ops-line bg-ops-panel px-0.5 py-0.5 text-[8px] text-ops-dim hover:border-ops-amber hover:text-ops-text"
                  }
                >
                  W{week}
                </button>
              );
            })}
          </div>
        </section>

        <WeekReadoutView state={state} week={effectiveWeek} />

        <section className="flex min-h-0 flex-col border border-ops-line bg-ops-panel">
          <div className="flex items-center justify-between gap-2 border-b border-ops-line bg-ops-panel-2 px-2 py-1">
            <span className="text-[9px] font-bold tracking-[0.12em] text-[#c7d0bd]">
              ECHO / DELAYED EFFECTS
            </span>
            <span className="border border-ops-line px-1 text-[8px] text-ops-dim">
              {echoEntries.length}
            </span>
          </div>
          {echoEntries.length === 0 ? (
            <p className="px-2 py-2 text-[10px] text-ops-dim">
              No Echo entries.
            </p>
          ) : (
            <ul className="max-h-[120px] space-y-1 overflow-y-auto px-2 py-1.5">
              {echoEntries.map((entry, index) => (
                <li
                  key={`${index}-${entry}`}
                  className="relative pl-2.5 text-[9px] leading-snug text-[#b9c3ae]"
                >
                  <span
                    aria-hidden="true"
                    className="absolute left-0 top-1 h-1 w-1 bg-ops-amber"
                  />
                  {entry}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </footer>
  );
}
