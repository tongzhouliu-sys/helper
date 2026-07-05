import { describe, expect, it } from "vitest";

import { SseClient, type EventSourceLike, type RealtimeEvent } from "./sse-client";

class FakeEventSource implements EventSourceLike {
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  listeners = new Map<string, (ev: { data: string; lastEventId?: string }) => void>();

  constructor(public url: string) {}

  addEventListener(type: string, listener: (ev: { data: string; lastEventId?: string }) => void) {
    this.listeners.set(type, listener);
  }
  close() {
    this.closed = true;
  }
  emit(type: string, data: object, lastEventId?: string) {
    this.listeners.get(type)?.({ data: JSON.stringify(data), lastEventId });
  }
}

function makeHarness() {
  const created: FakeEventSource[] = [];
  const timers: Array<{ fn: () => void; ms: number }> = [];
  const client = new SseClient({
    url: "/comm/stream",
    eventTypes: ["event.delivered", "task.created"],
    onEvent: (e) => events.push(e),
    createEventSource: (url) => {
      const s = new FakeEventSource(url);
      created.push(s);
      return s;
    },
    setTimeoutFn: (fn, ms) => {
      timers.push({ fn, ms });
      return timers.length - 1;
    },
    clearTimeoutFn: () => {},
    baseDelayMs: 1000,
    maxDelayMs: 30_000,
  });
  const events: RealtimeEvent[] = [];
  return { client, created, timers, events, runTimer: (i: number) => timers[i].fn() };
}

describe("SseClient", () => {
  it("delivers parsed events and tracks last-event-id", () => {
    const h = makeHarness();
    h.client.connect();
    h.created[0].onopen?.();
    h.created[0].emit("event.delivered", { id: "7", type: "event.delivered", ref_id: "e7", ts: "t" }, "7");
    expect(h.events).toEqual([{ id: "7", type: "event.delivered", ref_id: "e7", ts: "t" }]);
  });

  it("reconnects with exponential backoff and resumes from last-event-id", () => {
    const h = makeHarness();
    h.client.connect();
    h.created[0].onopen?.();
    h.created[0].emit("task.created", { id: "12", type: "task.created", ref_id: "t12", ts: "t" }, "12");

    // first drop → 1000ms backoff, reconnect carries last_event_id=12.
    h.created[0].onerror?.();
    expect(h.timers[0].ms).toBe(1000);
    expect(h.created[0].closed).toBe(true);
    h.runTimer(0);
    expect(h.created[1].url).toContain("last_event_id=12");

    // second consecutive drop → 2000ms (doubling).
    h.created[1].onerror?.();
    expect(h.timers[1].ms).toBe(2000);
  });

  it("resets backoff after a successful reconnection", () => {
    const h = makeHarness();
    h.client.connect();
    h.created[0].onerror?.();
    expect(h.timers[0].ms).toBe(1000);
    h.runTimer(0);
    h.created[1].onopen?.(); // success resets the attempt counter
    h.created[1].onerror?.();
    expect(h.timers[1].ms).toBe(1000); // back to base, not 2000
  });

  it("caps the backoff at maxDelayMs", () => {
    const h = makeHarness();
    expect(h.client.backoffDelay(20)).toBe(30_000);
  });

  it("stops reconnecting after close()", () => {
    const h = makeHarness();
    h.client.connect();
    h.client.close();
    h.created[0].onerror?.();
    expect(h.timers).toHaveLength(0);
  });
});
