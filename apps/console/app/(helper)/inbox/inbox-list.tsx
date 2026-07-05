"use client";

import { TtsButton } from "./tts-button";

/** Employee inbox list (V1.1 §6.3): timeline in the helper's own language,
 * each item with TTS playback; safety-redline content carries a back-
 * translation marker so the helper can verify a red-line message. */

export interface InboxItem {
  id: string;
  text: string;
  lang: string;
  level: string | null;
  back_translation?: string | null;
}

export function InboxList({ items }: { items: InboxItem[] }) {
  if (items.length === 0) return <p>暂无消息</p>;
  return (
    <ul data-testid="inbox" style={{ listStyle: "none", padding: 0 }}>
      {items.map((item) => (
        <li key={item.id} style={{ padding: "10px 0", borderBottom: "1px solid #f0f0f0" }}>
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
