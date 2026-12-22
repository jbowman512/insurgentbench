import { Shield } from "lucide-react";
import type { RunDescriptor, RunViewState } from "../lib/types";

interface CommandBarProps {
  runs: RunDescriptor[];
  run: RunDescriptor | null;
  selectedRunId: string | null;
  onSelectRun: (id: string) => void;
  state: RunViewState;
  loading: boolean;
  error: string | null;
}

function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

function liveLabel(state: RunViewState): string {
  const status = state.runStatus || "active";
  if (status === "active") {
    return state.streamEnded ? "ENDED" : "LIVE";
  }
  if (status === "valid") {
    return "FINAL";
  }
  return status.toUpperCase();
}

export function CommandBar({
  runs,
  run,
  selectedRunId,
  onSelectRun,
  state,
  loading,
  error,
}: CommandBarProps) {
  const week = state.activeWeek ?? state.latestState?.week ?? 0;
  const day = state.activeDay ?? state.latestState?.day ?? 0;
  const status = state.runStatus || "active";
  const isActive = status === "active" && !state.streamEnded;
  const phase = isActive ? "ORDERS" : "AFTER ACTION";
  const live = liveLabel(state);
  const isLive = live === "LIVE";

  return (
    <header className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-ops-line bg-gradient-to-b from-ops-panel-2 to-ops-panel px-4 py-2.5">
      <div className="flex min-w-0 items-center gap-3">
        <div
          aria-hidden="true"
          className="flex h-9 w-9 items-center justify-center border-2 border-ops-amber bg-ops-deep text-ops-amber shadow-[4px_4px_0_#0a0d09]"
        >
          <Shield aria-hidden="true" size={20} strokeWidth={2.25} />
        </div>
        <div className="min-w-0">
          <div className="text-[9px] uppercase tracking-[0.16em] text-ops-dim">
            InsurgentBench // Provincial Command
          </div>
          <div className="text-[17px] font-extrabold tracking-[0.08em] text-[#f0f2e8]">
            Veyra Operations Room
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-end gap-3">
        <div className="flex items-center gap-3 border border-ops-line bg-ops-deep px-3 py-1">
          <div className="flex items-baseline gap-1">
            <span className="text-[8px] tracking-[0.14em] text-ops-dim">
              WEEK
            </span>
            <strong className="text-[20px] leading-none tracking-[0.04em] text-[#f1f3e9]">
              {pad2(week)}
            </strong>
            <span className="text-[10px] text-ops-dim">/ 12</span>
          </div>
          <div className="flex items-baseline gap-1">
            <span className="text-[8px] tracking-[0.14em] text-ops-dim">
              DAY
            </span>
            <strong className="text-[20px] leading-none tracking-[0.04em] text-[#f1f3e9]">
              {pad2(day)}
            </strong>
            <span className="text-[10px] text-ops-dim">/ 84</span>
          </div>
          <div className="flex items-baseline gap-1">
            <span className="text-[8px] tracking-[0.14em] text-ops-dim">
              PHASE
            </span>
            <strong className="text-[12px] tracking-[0.04em] text-ops-amber">
              {phase}
            </strong>
          </div>
        </div>

        <span className="inline-flex items-center gap-1 border border-ops-amber/50 bg-ops-amber-bg px-2 py-1 text-[10px] font-bold tracking-[0.12em] text-ops-amber">
          OBSERVER VIEW
        </span>

        <div className="text-right">
          <div
            className={`inline-flex items-center gap-1.5 border px-1.5 py-0.5 text-[10px] font-bold tracking-[0.12em] ${
              isLive
                ? "border-ops-green/60 bg-ops-green/10 text-ops-green"
                : "border-ops-dim/60 bg-ops-deep text-ops-dim"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 rounded-full ${
                isLive ? "bg-ops-green" : "bg-ops-dim"
              }`}
            />
            {live} RUN
          </div>
          <div
            data-testid="run-label"
            className="mt-1 max-w-[420px] truncate text-[10px] text-ops-dim"
          >
            {run ? (
              <>
                <span className="text-[#b8c2ae]">{run.label}</span>
                <span className="mx-1">·</span>
                {run.model} / {run.provider} / seed {run.seed}
              </>
            ) : (
              "No run selected"
            )}
          </div>
        </div>

        <div className="flex min-w-0 items-center gap-2">
          {runs.length === 0 ? (
            <p className="max-w-[420px] text-[10px] text-ops-dim">
              {loading ? (
                "Loading runs..."
              ) : (
                <>
                  No runs found. Start one with{" "}
                  <code className="text-ops-amber">
                    insurgentbench run --provider openai --model MODEL_ID --out
                    results
                  </code>
                  .
                </>
              )}
            </p>
          ) : (
            <select
              aria-label="Run selector"
              value={selectedRunId ?? ""}
              onChange={(event) => onSelectRun(event.target.value)}
              className="max-w-[340px] border border-ops-line bg-ops-deep px-2 py-1 text-[10px] text-ops-text"
            >
              {!selectedRunId && (
                <option value="" disabled>
                  Select a run
                </option>
              )}
              {runs.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          )}
        </div>

        {error && (
          <div role="alert" className="text-[10px] text-ops-red">
            {error}
          </div>
        )}
      </div>
    </header>
  );
}
