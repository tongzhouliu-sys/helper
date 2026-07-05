"use client";

import type { EventView } from "@/lib/comm/api";

/** Timeline (V1.1 §6.2): three event kinds + system events are visually
 * distinguished (data-kind), voice events offer playback, share-audit system
 * events are visible. NO counting / statistics element appears anywhere
 * (G1). Visibility is already enforced server-side — the component renders
 * exactly what the API returns for the viewer. */

const KIND_LABEL: Record<string, string> = {
  issue_request: "问题 / 请求",
  recognition: "认可",
  clarification: "澄清",
  system: "系统",
};

export interface TimelineEvent extends EventView {
  /** optional: present when the delivered content carries a voice broadcast. */
  audio_url?: string | null;
}

export function Timeline({ events }: { events: TimelineEvent[] }) {
  if (events.length === 0) {
    return <p data-testid="timeline-empty">暂无记录</p>;
  }
  return (
    <ol data-testid="timeline" style={{ listStyle: "none", padding: 0 }}>
      {events.map((event) => (
        <li
          key={event.id}
          className={`timeline-event kind-${event.event_type}`}
          data-kind={event.event_type}
          style={{
            borderLeft: `3px solid ${event.event_type === "system" ? "#999" : "#3b82f6"}`,
            padding: "8px 12px",
            margin: "6px 0",
            fontStyle: event.event_type === "system" ? "italic" : "normal",
          }}
        >
          <span className="event-kind">{KIND_LABEL[event.event_type] ?? event.event_type}</span>
          {event.level && <span className="event-level"> · {event.level}</span>}
          {event.audio_url && (
            <audio controls data-testid="voice-playback" src={event.audio_url}>
              语音
            </audio>
          )}
          <time dateTime={event.delivered_at ?? undefined}> {event.delivered_at ?? ""}</time>
        </li>
      ))}
    </ol>
  );
}
