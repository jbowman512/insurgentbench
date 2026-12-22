import { useEffect, useRef, useState } from "react";
import { fetchRunDetail, fetchRuns, openRunStream } from "../lib/api";
import { applyStreamEvent, emptyRunState, hydrateRun } from "../lib/runState";
import type { RunDescriptor, RunViewState } from "../lib/types";

export interface WatcherHookResult {
  runs: RunDescriptor[];
  run: RunDescriptor | null;
  state: RunViewState;
  selectedRunId: string | null;
  selectRun: (id: string) => void;
  loading: boolean;
  error: string | null;
}

export function useRunStream(): WatcherHookResult {
  const [runs, setRuns] = useState<RunDescriptor[]>([]);
  const [state, setState] = useState<RunViewState>(() => emptyRunState());
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const requestToken = useRef(0);

  const selectRun = (id: string) => {
    setSelectedRunId(id);
  };

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetchRuns()
      .then((list) => {
        if (!active) {
          return;
        }
        setRuns(list);
        setSelectedRunId((current) => {
          if (current && list.some((item) => item.id === current)) {
            return current;
          }
          const firstActive = list.find((item) => item.active);
          return (firstActive ?? list[0])?.id ?? null;
        });
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load runs");
        setLoading(false);
      });
    return () => {
      active = false;
      requestToken.current += 1;
    };
  }, []);

  useEffect(() => {
    if (!selectedRunId) {
      setState(emptyRunState());
      return;
    }

    const token = ++requestToken.current;
    let source: EventSource | null = null;
    setLoading(true);
    setError(null);
    setState(emptyRunState());

    fetchRunDetail(selectedRunId)
      .then((detail) => {
        if (requestToken.current !== token) {
          return;
        }
        setState(hydrateRun(detail));
        setLoading(false);
        source = openRunStream(selectedRunId, (event) => {
          if (requestToken.current !== token) {
            return;
          }
          setState((current) => applyStreamEvent(current, event));
        });
      })
      .catch((err: unknown) => {
        if (requestToken.current !== token) {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load run");
        setLoading(false);
      });

    return () => {
      requestToken.current += 1;
      source?.close();
    };
  }, [selectedRunId]);

  const run =
    state.run ??
    runs.find((item) => item.id === selectedRunId) ??
    null;

  return {
    runs,
    run,
    state,
    selectedRunId,
    selectRun,
    loading,
    error,
  };
}

export const useWatcher = useRunStream;
