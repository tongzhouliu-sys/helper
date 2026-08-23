"use client";

import { useEffect, useRef } from "react";
import { useTranslations } from "next-intl";

import type { EventView } from "@/lib/comm/api";

import styles from "./timeline.module.css";

/** Timeline (V1.1 §6.2): three event kinds + system events are visually
 * distinguished (data-kind), voice events offer playback, share-audit system
 * events are visible. NO counting / statistics element appears anywhere
 * (G1). Visibility is already enforced server-side — the component renders
 * exactly what the API returns for the viewer. */

const KIND_LABEL_KEY: Record<string, string> = {
  issue_request: "issueRequest",
  recognition: "recognition",
  clarification: "clarification",
  system: "system",
};

export interface TimelineEvent extends EventView {
  /** optional: present when the delivered content carries a voice broadcast. */
  audio_url?: string | null;
}

export function Timeline({
  events,
  onRead,
}: {
  events: TimelineEvent[];
  onRead?: (id: string) => void;
}) {
  const t = useTranslations("workbench.timelinePanel");
  const te = useTranslations("workbench.eventEntry");
  const listRef = useRef<HTMLOListElement>(null);
  const readIds = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!onRead || typeof IntersectionObserver === "undefined") return;
    const root = listRef.current;
    if (!root) return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          const id = (entry.target as HTMLElement).dataset.id;
          if (!id || readIds.current.has(id)) continue;
          readIds.current.add(id);
          onRead(id);
        }
      },
      { threshold: 0.1 },
    );
    root.querySelectorAll<HTMLElement>("[data-id]").forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [events, onRead]);

  if (events.length === 0) {
    return (
      <p data-testid="timeline-empty" className={styles.empty}>
        {t("empty")}
      </p>
    );
  }
  return (
    <ol data-testid="timeline" ref={listRef} className={styles.list}>
      {events.map((event) => {
        const isSystem = event.event_type === "system";
        return (
          <li
            key={event.id}
            data-id={event.id}
            className={`${styles.item}${isSystem ? ` ${styles.itemSystem}` : ""} timeline-event kind-${event.event_type}`}
            data-kind={event.event_type}
          >
            <span className={styles.kind}>
              <span className="event-kind">
                {te(KIND_LABEL_KEY[event.event_type] ?? event.event_type)}
              </span>
            </span>
            {event.level && <span className={styles.level}> · {event.level}</span>}
            {(event.display_text ?? event.source_text) && (
              <p className={styles.body} data-testid="event-body">
                {event.display_text ?? event.source_text}
              </p>
            )}
            {event.audio_url && (
              <audio
                controls
                data-testid="voice-playback"
                className={styles.audio}
                src={event.audio_url}
              >
                {t("voice")}
              </audio>
            )}
            <time dateTime={event.delivered_at ?? undefined} className={styles.time}>
              {event.delivered_at ?? ""}
            </time>
          </li>
        );
      })}
    </ol>
  );
}
