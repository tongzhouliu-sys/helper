"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@/app/components/ui/button";
import { Select, Textarea } from "@/app/components/ui/form-controls";
import type { CommApi, CurrentDraft, EntryDetail, EventType } from "@/lib/comm/api";

export const EVENT_KINDS: ReadonlyArray<{ value: EventType; labelKey: string }> = [
  { value: "issue_request", labelKey: "issueRequest" },
  { value: "recognition", labelKey: "recognition" },
  { value: "clarification", labelKey: "clarification" },
];
export const LEVELS = ["safety_redline", "hard_standard", "preference"] as const;

export interface DraftReviewPanelProps {
  draft: CurrentDraft;
  entries: EntryDetail[];
  toneFlags?: string[];
  api: CommApi;
  onDone?: (action: "sent" | "modified" | "cancelled") => void;
}

export function DraftReviewPanel({ draft, entries, toneFlags = [], api, onDone }: DraftReviewPanelProps) {
  const t = useTranslations("workbench.draftReview");
  const te = useTranslations("workbench.eventEntry");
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
    <section aria-label={t("ariaSection")}>
      <div style={compareRow}>
        <div style={{ flex: 1 }}>
          <h3>{t("source")}</h3>
          <p data-testid="source-text">{draft.source_text}</p>
        </div>
        <div style={{ flex: 1 }}>
          <h3>{t("target")}</h3>
          <p data-testid="target-text">{draft.target_text}</p>
        </div>
      </div>

      {entries.length > 0 && (
        <div data-testid="entry-chips" style={chipRow}>
          {entries.map((entry) => (
            <span key={entry.id} className="entry-chip">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setOpenChip(openChip === entry.id ? null : entry.id)}
              >
                {entry.canonical_text}
              </Button>
              {openChip === entry.id && (
                <span role="dialog" className="entry-popover">
                  <strong>{entry.canonical_text}</strong>
                  <div>{t("reason")}{entry.reason}</div>
                  <div>{t("counterConsensus")}{entry.consensus_state ?? "—"}</div>
                  <div>{t("confirmedAt")}{entry.confirmed_at ?? "—"}</div>
                </span>
              )}
            </span>
          ))}
        </div>
      )}

      <label style={fieldLabel}>
        {t("eventType")}
        <Select value={eventType} onChange={(e) => setEventType(e.target.value as EventType)}>
          {EVENT_KINDS.map((k) => (
            <option key={k.value} value={k.value}>
              {te(k.labelKey)}
            </option>
          ))}
        </Select>
      </label>
      <label style={fieldLabel}>
        {t("level")}
        <Select value={level} onChange={(e) => setLevel(e.target.value)}>
          {LEVELS.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </Select>
      </label>

      {toneFlags.length > 0 && (
        <p role="note" data-testid="tone-hint">
          {t("toneHint")}{toneFlags.join("、")}
        </p>
      )}

      <div>
        <Textarea
          aria-label={t("modifyAria")}
          value={modifyInput}
          onChange={(e) => setModifyInput(e.target.value)}
          placeholder={t("modifyPlaceholder")}
        />
      </div>

      <div style={actionRow}>
        <Button variant="primary" type="button" disabled={busy} onClick={send}>
          {t("send")}
        </Button>
        <Button variant="secondary" type="button" disabled={busy} onClick={modify}>
          {t("modify")}
        </Button>
        <Button variant="danger" type="button" disabled={busy} onClick={cancel}>
          {t("cancel")}
        </Button>
      </div>
    </section>
  );
}

const compareRow = { display: "flex", gap: 16, flexWrap: "wrap" } as const;
const chipRow = { display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" } as const;
const fieldLabel = { display: "grid", gap: 4, margin: "8px 0" } as const;
const actionRow = { display: "flex", gap: 8 } as const;
