/**
 * SSE client for GET /comm/stream (V1.1 §2.3, E8-T01). Wraps EventSource with
 * exponential-backoff reconnection and Last-Event-ID resumption: on error it
 * closes, waits a backoff that doubles up to a cap, and reconnects carrying
 * the last seen event id (as a query param, which the endpoint also accepts)
 * so no event is missed across a drop. EventSource / timers are injectable so
 * the reconnect behaviour is unit-testable without a browser.
 */

export interface RealtimeEvent {
  id: string;
  type: string;
  ref_id: string;
  ts: string;
}

export type ConnectionStatus = "connecting" | "open" | "closed";

/** The subset of EventSource this client uses (so tests can fake it). */
export interface EventSourceLike {
  onopen: (() => void) | null;
  onerror: (() => void) | null;
  addEventListener(type: string, listener: (ev: { data: string; lastEventId?: string }) => void): void;
  close(): void;
}

export interface SseClientOptions {
  url: string;
  /** The closed set of SSE event types to listen for (V1.1 §2.3). */
  eventTypes: readonly string[];
  onEvent: (event: RealtimeEvent) => void;
  onStatusChange?: (status: ConnectionStatus) => void;
  createEventSource?: (url: string) => EventSourceLike;
  setTimeoutFn?: (fn: () => void, ms: number) => number;
  clearTimeoutFn?: (handle: number) => void;
  baseDelayMs?: number;
  maxDelayMs?: number;
}

const DEFAULT_BASE_DELAY_MS = 1000;
const DEFAULT_MAX_DELAY_MS = 30_000;

export const SSE_EVENT_TYPES = [
  "event.delivered",
  "draft.updated",
  "draft.transcript_ready",
  "task.created",
  "task.resolved",
  "summary.ready",
] as const;

export class SseClient {
  private source: EventSourceLike | null = null;
  private lastEventId: string | null = null;
  private attempt = 0;
  private reconnectHandle: number | null = null;
  private stopped = false;

  private readonly createEventSource: (url: string) => EventSourceLike;
  private readonly setTimeoutFn: (fn: () => void, ms: number) => number;
  private readonly clearTimeoutFn: (handle: number) => void;
  private readonly baseDelayMs: number;
  private readonly maxDelayMs: number;

  constructor(private readonly options: SseClientOptions) {
    this.createEventSource =
      options.createEventSource ?? ((url) => new EventSource(url) as unknown as EventSourceLike);
    this.setTimeoutFn =
      options.setTimeoutFn ?? ((fn, ms) => setTimeout(fn, ms) as unknown as number);
    this.clearTimeoutFn = options.clearTimeoutFn ?? ((h) => clearTimeout(h));
    this.baseDelayMs = options.baseDelayMs ?? DEFAULT_BASE_DELAY_MS;
    this.maxDelayMs = options.maxDelayMs ?? DEFAULT_MAX_DELAY_MS;
  }

  /** Delay before the next reconnect: base * 2^attempt, capped. */
  backoffDelay(attempt: number): number {
    return Math.min(this.baseDelayMs * 2 ** attempt, this.maxDelayMs);
  }

  connect(): void {
    this.stopped = false;
    this.open();
  }

  close(): void {
    this.stopped = true;
    if (this.reconnectHandle !== null) {
      this.clearTimeoutFn(this.reconnectHandle);
      this.reconnectHandle = null;
    }
    this.source?.close();
    this.source = null;
    this.options.onStatusChange?.("closed");
  }

  private connectionUrl(): string {
    if (this.lastEventId === null) return this.options.url;
    const sep = this.options.url.includes("?") ? "&" : "?";
    return `${this.options.url}${sep}last_event_id=${encodeURIComponent(this.lastEventId)}`;
  }

  private open(): void {
    this.options.onStatusChange?.("connecting");
    const source = this.createEventSource(this.connectionUrl());
    this.source = source;

    source.onopen = () => {
      this.attempt = 0; // a successful connection resets the backoff
      this.options.onStatusChange?.("open");
    };
    source.onerror = () => this.scheduleReconnect();

    for (const type of this.options.eventTypes) {
      source.addEventListener(type, (ev) => {
        const parsed = JSON.parse(ev.data) as RealtimeEvent;
        this.lastEventId = ev.lastEventId ?? parsed.id ?? this.lastEventId;
        this.options.onEvent(parsed);
      });
    }
  }

  private scheduleReconnect(): void {
    if (this.stopped || this.reconnectHandle !== null) return;
    this.source?.close();
    this.source = null;
    this.options.onStatusChange?.("closed");

    const delay = this.backoffDelay(this.attempt);
    this.attempt += 1;
    this.reconnectHandle = this.setTimeoutFn(() => {
      this.reconnectHandle = null;
      if (!this.stopped) this.open();
    }, delay);
  }
}
