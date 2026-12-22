import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { openRunStream } from "./api";
import type { StreamEvent } from "./types";

class FakeEventSource {
  static instances: FakeEventSource[] = [];
  url: string;
  listeners: Record<string, ((event: Event) => void)[]> = {};
  closed = false;

  constructor(url: string) {
    this.url = url;
    FakeEventSource.instances.push(this);
  }

  addEventListener(name: string, fn: (event: Event) => void) {
    (this.listeners[name] ||= []).push(fn);
  }

  close() {
    this.closed = true;
  }

  emit(name: string, data?: string) {
    const event = (data === undefined
      ? {}
      : { data }) as MessageEvent;
    for (const fn of this.listeners[name] ?? []) {
      fn(event);
    }
  }
}

beforeEach(() => {
  FakeEventSource.instances = [];
  vi.stubGlobal("EventSource", FakeEventSource as unknown as typeof EventSource);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("openRunStream", () => {
  it("ignores native EventSource connection errors", () => {
    const events: StreamEvent[] = [];
    openRunStream("fake__m1__seed-101", (event) => events.push(event));
    const source = FakeEventSource.instances[0];

    source.emit("error");
    source.emit("error", "");

    expect(events).toEqual([]);
    expect(source.closed).toBe(false);
  });

  it("forwards server-sent error events with parsed data", () => {
    const events: StreamEvent[] = [];
    openRunStream("fake__m1__seed-101", (event) => events.push(event));
    const source = FakeEventSource.instances[0];

    source.emit("error", JSON.stringify({ message: "stream broke" }));

    expect(events).toEqual([
      { event: "error", data: { message: "stream broke" } },
    ]);
  });

  it("forwards stream_end and closes the source", () => {
    const events: StreamEvent[] = [];
    openRunStream("fake__m1__seed-101", (event) => events.push(event));
    const source = FakeEventSource.instances[0];

    source.emit("stream_end", JSON.stringify({ reason: "finished" }));

    expect(events).toEqual([
      { event: "stream_end", data: { reason: "finished" } },
    ]);
    expect(source.closed).toBe(true);
  });
});
