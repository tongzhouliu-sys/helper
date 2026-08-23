"use client";

import { useEffect, useRef } from "react";

import { TtsButton } from "./tts-button";

/** Employee inbox list (V1.1 §6.3): timeline in the helper's own language,
 * each item with TTS playback; safety-redline content carries a back-
 * translation marker so the helper can verify a red-line message. When an
 * item scrolls into view it reports `read` once (activating the E7-T10
 * WhatsApp escalation-cancel hook) — no unread counts anywhere (G1). */

export interface InboxItem {
  id: string;
  text: string;
  lang: string;
  level: string | null;
  back_translation?: string | null;
}

export function InboxList({
  items,
  onRead,
}: {
  items: InboxItem[];
  onRead?: (id: string) => void;
}) {
  const listRef = useRef<HTMLUListElement>(null);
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
  }, [items, onRead]);

  if (items.length === 0) return <p>暂无消息</p>;
  return (
    <ul data-testid="inbox" ref={listRef} style={{ listStyle: "none", padding: 0 }}>
      {items.map((item) => (
        <li
          key={item.id}
          data-id={item.id}
          style={{ padding: "10px 0", borderBottom: "1px solid #f0f0f0" }}
        >
          <p>{item.text}</p>
          {item.level === "safety_redline" && item.back_translation && (
            <p
              className="redline-backtranslation"
              data-testid="redline-marker"
              style={{ color: "#b91c1c" }}
            >
              ⚠ 红线回译：{item.back_translation}
            </p>
          )}
          <TtsButton text={item.text} lang={item.lang} />
        </li>
      ))}
    </ul>
  );
}
