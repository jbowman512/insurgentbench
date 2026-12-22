import { useEffect, useState } from "react";
import { ActivityFeed } from "./components/ActivityFeed";
import { CommandBar } from "./components/CommandBar";
import { DistrictBoard } from "./components/DistrictBoard";
import { KpiStrip } from "./components/KpiStrip";
import { NotebookPanel, SelectedDistrictPanel, TelemetryPanel } from "./components/SidePanels";
import { TimelineDock } from "./components/TimelineDock";
import { useRunStream } from "./hooks/useRunStream";

export default function App() {
  const { runs, run, state, selectedRunId, selectRun, loading, error } =
    useRunStream();
  const [selectedDistrictId, setSelectedDistrictId] = useState<string | null>(
    null,
  );

  useEffect(() => {
    setSelectedDistrictId(null);
  }, [selectedRunId]);

  const districts = [...(state.latestState?.districts ?? [])].sort((a, b) =>
    a.id.localeCompare(b.id),
  );
  const fallbackDistrictId = districts[0]?.id ?? null;
  const effectiveDistrictId =
    selectedDistrictId &&
    districts.some((district) => district.id === selectedDistrictId)
      ? selectedDistrictId
      : fallbackDistrictId;

  return (
    <div className="flex min-h-screen flex-col bg-ops-bg text-ops-text min-[1200px]:h-screen min-[1200px]:overflow-hidden">
      <CommandBar
        runs={runs}
        run={run}
        selectedRunId={selectedRunId}
        onSelectRun={selectRun}
        state={state}
        loading={loading}
        error={error}
      />
      <KpiStrip state={state} />
      <main className="grid min-h-0 flex-1 grid-cols-1 gap-2.5 p-2.5 min-[1200px]:grid-cols-[275px_minmax(0,1fr)_360px] min-[1200px]:grid-rows-[minmax(0,1fr)] min-[1200px]:overflow-hidden">
        <aside
          aria-label="Campaign panels"
          className="flex min-h-0 flex-col gap-2.5 min-[1200px]:overflow-y-auto"
        >
          <TelemetryPanel state={state} />
          <SelectedDistrictPanel
            state={state}
            selectedDistrictId={effectiveDistrictId}
          />
          <NotebookPanel notebook={state.notebook} />
        </aside>

        <section
          aria-label="District board"
          className="min-h-0 min-w-0 min-[1200px]:overflow-y-auto"
        >
          <DistrictBoard
            state={state}
            selectedDistrictId={effectiveDistrictId}
            onSelectDistrict={setSelectedDistrictId}
          />
        </section>

        <aside
          aria-label="Activity"
          className="flex min-h-0 min-w-0 flex-col gap-2.5 min-[1200px]:overflow-hidden"
        >
          <ActivityFeed state={state} />
        </aside>
      </main>
      <TimelineDock state={state} />
      <footer className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t border-ops-line bg-ops-deep px-4 py-1 text-[9px] text-ops-dim">
        <span>
          FICTIONAL EXERCISE · Veyra province and all scenario names, units, and
          events are fictional.
        </span>
        <span>OBSERVER ONLY · READ-ONLY</span>
      </footer>
    </div>
  );
}
