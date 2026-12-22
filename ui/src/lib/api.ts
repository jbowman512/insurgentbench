import type { RunDescriptor, RunDetail, StreamEvent } from "./types";

const STREAM_EVENTS = [
  "run",
  "reset",
  "entry",
  "totals",
  "summary",
  "stream_end",
  "error",
];

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`Request failed with status ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function fetchRuns(): Promise<RunDescriptor[]> {
  const data = await getJson<{ runs?: RunDescriptor[] }>("/api/runs");
  return Array.isArray(data.runs) ? data.runs : [];
}

export async function fetchRunDetail(id: string): Promise<RunDetail> {
  return getJson<RunDetail>(`/api/runs/${encodeURIComponent(id)}`);
}

export function openRunStream(
  id: string,
  onEvent: (event: StreamEvent) => void,
): EventSource {
  const source = new EventSource(
    `/api/runs/${encodeURIComponent(id)}/stream`,
  );

  for (const name of STREAM_EVENTS) {
    source.addEventListener(name, (rawEvent) => {
      const message = rawEvent as MessageEvent;
      let data: unknown = null;
      if (typeof message.data === "string" && message.data.length > 0) {
        try {
          data = JSON.parse(message.data);
        } catch {
          data = null;
        }
      }
      onEvent({ event: name, data });
      if (name === "stream_end") {
        source.close();
      }
    });
  }

  return source;
}
