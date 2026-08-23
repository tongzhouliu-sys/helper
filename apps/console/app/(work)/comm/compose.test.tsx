import { fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/lib/i18n";
import { renderWithI18n } from "@/lib/test/render-with-i18n";
import type { CommApi } from "@/lib/comm/api";
import type { Recorder } from "@/lib/comm/recorder";
import { ComposePanel, EVENT_ENTRIES } from "./compose";

function renderPage(ui: React.ReactElement) {
  return renderWithI18n(ui);
}

// zh default-locale labels for the three event kinds, matching EVENT_ENTRIES.
const EVENT_LABELS: Record<string, string> = {
  issueRequest: "问题 / 请求",
  recognition: "认可",
  clarification: "澄清",
  record: "录音",
  stopRecording: "停止录音",
  confirmGenerate: "确认并生成",
};
function tLabel(key: string): string {
  return EVENT_LABELS[key];
}

function stubApi(): CommApi {
  return {
    createTextDraft: vi.fn().mockResolvedValue({ draft_id: "d-text" }),
    createVoiceDraft: vi.fn().mockResolvedValue({ draft_id: "d-voice" }),
    voiceUploadUrl: vi
      .fn()
      .mockResolvedValue({ upload_url: "https://oss/v", media_ref: "ref", key: "k", expires_at: 1 }),
    imageUploadUrl: vi
      .fn()
      .mockResolvedValue({ upload_url: "https://oss/i", media_ref: "ref", key: "k", expires_at: 1 }),
    uploadTo: vi.fn().mockResolvedValue(undefined),
    transcriptConfirm: vi.fn().mockResolvedValue({ draft_id: "d-voice" }),
    getCurrentDraft: vi.fn(),
    confirmDraft: vi.fn(),
    patchDraft: vi.fn(),
    deleteDraft: vi.fn(),
  } as unknown as CommApi;
}

describe("ComposePanel", () => {
  it("renders the three event kinds at the same level (equal weight)", () => {
    const { container, getByText } = renderPage(<ComposePanel api={stubApi()} />);
    const entries = container.querySelectorAll(".event-entry");
    expect(entries).toHaveLength(3);
    // all three are siblings in the same group → same visual level.
    const parents = new Set(Array.from(entries).map((e) => e.parentElement));
    expect(parents.size).toBe(1);
    // recognition is a first-class button, not hidden behind a menu.
    for (const entry of EVENT_ENTRIES) getByText(tLabel(entry.labelKey));
  });

  it("drives recording → transcript-confirm (API stubbed)", async () => {
    const api = stubApi();
    const recorder: Recorder = {
      start: vi.fn().mockResolvedValue(undefined),
      stop: vi.fn().mockResolvedValue(new Blob(["audio"], { type: "audio/webm" })),
    };
    const { getByText, queryByTestId, rerender } = renderPage(
      <ComposePanel api={api} recorder={recorder} transcript={null} />,
    );

    fireEvent.click(getByText(tLabel("record")));
    await waitFor(() => expect(recorder.start).toHaveBeenCalled());
    fireEvent.click(getByText(tLabel("stopRecording")));

    await waitFor(() => expect(api.createVoiceDraft).toHaveBeenCalledWith("ref"));
    expect(api.voiceUploadUrl).toHaveBeenCalled();
    expect(api.uploadTo).toHaveBeenCalled();

    // the transcript arrives over SSE → confirm step appears.
    rerender(
      <I18nProvider>
        <ComposePanel api={api} recorder={recorder} transcript={{ draftId: "d-voice", text: "clean the kitchen" }} />
      </I18nProvider>,
    );
    expect(queryByTestId("transcript-confirm")).not.toBeNull();

    fireEvent.click(getByText(tLabel("confirmGenerate")));
    await waitFor(() =>
      expect(api.transcriptConfirm).toHaveBeenCalledWith("d-voice", "clean the kitchen"),
    );
  });
});
