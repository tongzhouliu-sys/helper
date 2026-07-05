"use client";

import { useEffect, useRef } from "react";

import { SseClient, SSE_EVENT_TYPES, type RealtimeEvent } from "./sse-client";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

/** Connect to GET /comm/stream for the session and invoke `onEvent` for each
 * realtime message (E8-T01/T02). The SseClient handles reconnection; callers
 * typically invalidate TanStack Query caches or refetch on the event. */
export function useRealtime(onEvent: (event: RealtimeEvent) => void): void {
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    const client = new SseClient({
      url: `${API_BASE_URL}/comm/stream`,
      eventTypes: SSE_EVENT_TYPES,
      onEvent: (event) => handler.current(event),
      createEventSource: (url) =>
        new EventSource(url, { withCredentials: true }) as unknown as never,
    });
    client.connect();
    return () => client.close();
  }, []);
}
