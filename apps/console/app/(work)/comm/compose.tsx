"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@/app/components/ui/button";
import { Textarea } from "@/app/components/ui/form-controls";
import { commApi, submitVoiceDraft, type CommApi, type EventType } from "@/lib/comm/api";
import { MediaRecorderRecorder, type Recorder } from "@/lib/comm/recorder";

/** The three event kinds carry EQUAL weight (V1.1 §6.2, K2 negative-bias
 * mitigation): recognition is a first-class button, not a secondary action. */
export const EVENT_ENTRIES: ReadonlyArray<{ type: EventType; labelKey: string }> = [
  { type: "issue_request", labelKey: "issueRequest" },
  { type: "recognition", labelKey: "recognition" },
  { type: "clarification", labelKey: "clarification" },
];

export interface ComposePanelProps {
  api?: CommApi;
  recorder?: Recorder;
  /** Transcript pushed from SSE draft.transcript_ready (parent wires it). */
  transcript?: { draftId: string; text: string } | null;
}

export function ComposePanel({
  api = commApi,
  recorder = new MediaRecorderRecorder(),
  transcript = null,
}: ComposePanelProps) {
  const t = useTranslations("workbench.composePanel");
  const te = useTranslations("workbench.eventEntry");
  const [selected, setSelected] = useState<EventType>("issue_request");
  const [text, setText] = useState("");
  const [recording, setRecording] = useState(false);
  const [awaitingTranscript, setAwaitingTranscript] = useState(false);
  const [editedTranscript, setEditedTranscript] = useState("");
  const [status, setStatus] = useState<string | null>(null);

  const submitText = async () => {
    if (!text.trim()) return;
    await api.createTextDraft(text, selected);
    setText("");
    setStatus(t("submitted"));
  };

  const startRecording = async () => {
    await recorder.start();
    setRecording(true);
  };

  const stopRecording = async () => {
    const blob = await recorder.stop();
    setRecording(false);
    await submitVoiceDraft(api, blob);
    setAwaitingTranscript(true);
    setStatus(t("transcribing"));
  };

  const uploadImage = async (file: File) => {
    const presign = await api.imageUploadUrl();
    await api.uploadTo(presign.upload_url, file);
    setStatus(t("imageUploaded"));
  };

  const confirmTranscript = async () => {
    if (!transcript) return;
    await api.transcriptConfirm(transcript.draftId, editedTranscript || transcript.text);
    setAwaitingTranscript(false);
    setStatus(t("transcriptConfirmed"));
  };

  const showTranscriptStep = awaitingTranscript && transcript;

  return (
    <section aria-label={t("ariaSection")}>
      <div role="group" aria-label={t("ariaEventType")} data-testid="event-entries" style={entriesRow}>
        {EVENT_ENTRIES.map((entry) => (
          <Button
            key={entry.type}
            type="button"
            variant={selected === entry.type ? "primary" : "secondary"}
            className="event-entry"
            aria-pressed={selected === entry.type}
            onClick={() => setSelected(entry.type)}
          >
            {te(entry.labelKey)}
          </Button>
        ))}
      </div>

      {showTranscriptStep ? (
        <div data-testid="transcript-confirm">
          <p>{t("transcriptConfirm")}</p>
          <Textarea
            aria-label={t("ariaFreeInput")}
            defaultValue={transcript.text}
            onChange={(e) => setEditedTranscript(e.target.value)}
          />
          <div style={entriesRow}>
            <Button variant="primary" type="button" onClick={confirmTranscript}>
              {t("confirmGenerate")}
            </Button>
          </div>
        </div>
      ) : (
        <>
          <Textarea
            aria-label={t("ariaFreeInput")}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t("freeInputPlaceholder")}
          />
          <div style={entriesRow}>
            <Button variant="primary" type="button" onClick={submitText}>
              {t("submit")}
            </Button>
            {recording ? (
              <Button variant="secondary" type="button" onClick={stopRecording}>
                {t("stopRecording")}
              </Button>
            ) : (
              <Button variant="secondary" type="button" onClick={startRecording}>
                {t("record")}
              </Button>
            )}
            <label style={imageLabel}>
              {t("image")}
              <input
                type="file"
                accept="image/*"
                onChange={(e) => e.target.files?.[0] && uploadImage(e.target.files[0])}
              />
            </label>
          </div>
        </>
      )}

      {status && <p role="status">{status}</p>}
    </section>
  );
}

const entriesRow = { display: "flex", gap: 8, margin: "8px 0", flexWrap: "wrap" } as const;
const imageLabel = { display: "inline-flex", alignItems: "center", gap: 4 } as const;
