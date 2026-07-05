import { fireEvent, render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { CommApi } from "@/lib/comm/api";
import type { Recorder } from "@/lib/comm/recorder";
import { ComposePanel, EVENT_ENTRIES } from "./compose";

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
    const { container, getByText } = render(<ComposePanel api={stubApi()} />);
    const entries = container.querySelectorAll(".event-entry");
    expect(entries).toHaveLength(3);
    // all three are siblings in the same group → same visual level.
    const parents = new Set(Array.from(entries).map((e) => e.parentElement));
    expect(parents.size).toBe(1);
    // recognition is a first-class button, not hidden behind a menu.
    for (const entry of EVENT_ENTRIES) getByText(entry.label);
  });

  it("drives recording → transcript-confirm (API stubbed)", async () => {
    const api = stubApi();
    const recorder: Recorder = {
      start: vi.fn().mockResolvedValue(undefined),
      stop: vi.fn().mockResolvedValue(new Blob(["audio"], { type: "audio/webm" })),
    };
    const { getByText, queryByTestId, rerender } = render(
      <ComposePanel api={api} recorder={recorder} transcript={null} />,
    );

    fireEvent.click(getByText("录音"));
    await waitFor(() => expect(recorder.start).toHaveBeenCalled());
    fireEvent.click(getByText("停止录音"));

    await waitFor(() => expect(api.createVoiceDraft).toHaveBeenCalledWith("ref"));
    expect(api.voiceUploadUrl).toHaveBeenCalled();
    expect(api.uploadTo).toHaveBeenCalled();

    // the transcript arrives over SSE → confirm step appears.
    rerender(<ComposePanel api={api} recorder={recorder} transcript={{ draftId: "d-voice", text: "clean the kitchen" }} />);
    expect(queryByTestId("transcript-confirm")).not.toBeNull();

    fireEvent.click(getByText("确认并生成"));
    await waitFor(() =>
      expect(api.transcriptConfirm).toHaveBeenCalledWith("d-voice", "clean the kitchen"),
    );
  });
});
