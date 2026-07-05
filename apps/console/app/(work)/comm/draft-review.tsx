"use client";

import { useState } from "react";

import type { CommApi, CurrentDraft, EventType } from "@/lib/comm/api";

/** A referenced FKB entry as shown in a chip popover — the counterpart's
 * consensus is surfaced so the employer sees where understanding stands. */
export interface EntryDetail {
  id: string;
  canonical_text: string;
  reason: string;
  consensus_state: string;
  confirmed_at: string | null;
}

const EVENT_KINDS: ReadonlyArray<{ value: EventType; label: string }> = [
  { value: "issue_request", label: "问题 / 请求" },
  { value: "recognition", label: "认可" },
  { value: "clarification", label: "澄清" },
];
const LEVELS = ["safety_redline", "hard_standard", "preference"] as const;

export interface DraftReviewPanelProps {
  draft: CurrentDraft;
  entries: EntryDetail[];
  toneFlags?: string[];
  api: CommApi;
  onDone?: (action: "sent" | "modified" | "cancelled") => void;
}

export function DraftReviewPanel({ draft, entries, toneFlags = [], api, onDone }: DraftReviewPanelProps) {
  const [eventType, setEventType] = useState<EventType>(
    (draft.event_type as EventType) ?? "issue_request",
  );
  const [level, setLevel] = useState<string>(draft.level ?? "hard_standard");
  const [openChip, setOpenChip] = useState<string | null>(null);
  const [modifyInput, setModifyInput] = useState("");
  const [busy, setBusy] = useState(false);

  const send = async () => {
    setBusy(true);
    await api.confirmDraft(draft.draft_id, { event_type: eventType, level });
    onDone?.("sent");
  };
  const modify = async () => {
    if (!modifyInput.trim()) return;
    setBusy(true);
    await api.patchDraft(draft.draft_id, modifyInput);
    onDone?.("modified");
  };
  const cancel = async () => {
    setBusy(true);
    await api.deleteDraft(draft.draft_id);
    onDone?.("cancelled");
  };

  return (
    <section aria-label="草稿评审">
      <div style={{ display: "flex", gap: 16 }}>
        <div style={{ flex: 1 }}>
          <h3>源语言</h3>
          <p data-testid="source-text">{draft.source_text}</p>
        </div>
        <div style={{ flex: 1 }}>
          <h3>译文</h3>
          <p data-testid="target-text">{draft.target_text}</p>
        </div>
      </div>

      <div data-testid="entry-chips" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {entries.map((entry) => (
          <span key={entry.id} className="entry-chip">
            <button type="button" onClick={() => setOpenChip(openChip === entry.id ? null : entry.id)}>
              {entry.canonical_text}
            </button>
            {openChip === entry.id && (
              <span role="dialog" className="entry-popover">
                <strong>{entry.canonical_text}</strong>
                <div>原因：{entry.reason}</div>
                <div>对方共识：{entry.consensus_state}</div>
                <div>确认时间：{entry.confirmed_at ?? "—"}</div>
              </span>
            )}
          </span>
        ))}
      </div>

      <label>
        事件类型
        <select value={eventType} onChange={(e) => setEventType(e.target.value as EventType)}>
          {EVENT_KINDS.map((k) => (
            <option key={k.value} value={k.value}>
              {k.label}
            </option>
          ))}
        </select>
      </label>
      <label>
        级别
        <select value={level} onChange={(e) => setLevel(e.target.value)}>
          {LEVELS.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>
      </label>

      {toneFlags.length > 0 && (
        <p role="note" data-testid="tone-hint">
          语气提示（仅提示，不拦截）：{toneFlags.join("、")}
        </p>
      )}

      <div>
        <textarea
          aria-label="修改补充"
          value={modifyInput}
          onChange={(e) => setModifyInput(e.target.value)}
          placeholder="补充说明后点「修改」重新生成"
        />
      </div>

      <div style={{ display: "flex", gap: 8 }}>
        <button type="button" disabled={busy} onClick={send}>
          发送
        </button>
        <button type="button" disabled={busy} onClick={modify}>
          修改
        </button>
        <button type="button" disabled={busy} onClick={cancel}>
          取消
        </button>
      </div>
    </section>
  );
}
