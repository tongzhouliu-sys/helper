import { describe, expect, it, vi } from "vitest";

import { submitVoiceDraft, type CommApi } from "./api";

describe("submitVoiceDraft", () => {
  it("presigns, uploads the blob, then creates the voice draft", async () => {
    const api = {
      voiceUploadUrl: vi
        .fn()
        .mockResolvedValue({ upload_url: "https://oss/x", media_ref: "ref-1", key: "k", expires_at: 1 }),
      uploadTo: vi.fn().mockResolvedValue(undefined),
      createVoiceDraft: vi.fn().mockResolvedValue({ draft_id: "d-1" }),
    } as unknown as CommApi;
    const blob = new Blob(["audio"], { type: "audio/webm" });

    const draftId = await submitVoiceDraft(api, blob);

    expect(draftId).toBe("d-1");
    expect(api.voiceUploadUrl).toHaveBeenCalledOnce();
    expect(api.uploadTo).toHaveBeenCalledWith("https://oss/x", blob);
    expect(api.createVoiceDraft).toHaveBeenCalledWith("ref-1");
  });
});
