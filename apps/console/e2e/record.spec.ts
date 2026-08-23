import { expect, test } from "@playwright/test";

import { sseBody } from "./stubs";

/** Stub the browser audio stack so the voice record button works headlessly:
 * getUserMedia resolves, and MediaRecorder emits a data chunk then stops. */
async function stubAudioStack(page: import("@playwright/test").Page): Promise<void> {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      value: {
        getUserMedia: async () => new MediaStream(),
      },
      configurable: true,
    });
    class FakeMediaRecorder {
      static isTypeSupported() {
        return true;
      }
      stream: MediaStream;
      ondataavailable: ((e: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      constructor(stream: MediaStream) {
        this.stream = stream;
      }
      start() {
        queueMicrotask(() => {
          this.ondataavailable?.({ data: new Blob(["audio"], { type: "audio/webm" }) });
        });
      }
      stop() {
        queueMicrotask(() => {
          this.stream.getTracks().forEach((t) => t.stop());
          this.onstop?.();
        });
      }
    }
    Object.defineProperty(window, "MediaRecorder", { value: FakeMediaRecorder });
  });
}

test.beforeEach(async ({ page }) => {
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: ": idle\n\n" }),
  );
});

test("helper record page resumes a draft and sends through the single confirm gate", async ({
  page,
}) => {
  await page.route("**/comm/drafts/current", (route) =>
    route.fulfill({
      json: {
        draft_id: "d-1",
        source_text: "厨房台面要擦",
        target_text: "Wipe the counter",
        event_type: "issue_request",
        level: "hard_standard",
        referenced_entries: ["entry-1"],
      },
    }),
  );
  await page.route("**/comm/entries?ids=entry-1", (route) =>
    route.fulfill({
      json: [
        {
          id: "entry-1",
          canonical_text: "厨房台面每日擦拭",
          reason: "防止油渍堆积",
          level: "hard_standard",
          consensus_state: "informed",
          confirmed_at: null,
        },
      ],
    }),
  );

  let confirmed: unknown = null;
  await page.route("**/comm/drafts/d-1/confirm", async (route) => {
    confirmed = route.request().postDataJSON();
    await route.fulfill({ json: { draft_id: "d-1", status: "send_enqueued" } });
  });

  await page.goto("/record");
  await expect(page.getByText("Wipe the counter")).toBeVisible();

  // chips popover surfaces the counterpart's consensus from E10-T04.
  await page.getByRole("button", { name: "厨房台面每日擦拭" }).click();
  await expect(page.getByText("原因：防止油渍堆积")).toBeVisible();
  await expect(page.getByText("对方共识：informed")).toBeVisible();

  await page.getByRole("button", { name: "发送" }).click();
  await expect.poll(() => confirmed).toMatchObject({
    event_type: "issue_request",
    level: "hard_standard",
  });
});

test("helper record page reacts to draft.updated SSE and cancels a draft", async ({ page }) => {
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({
      contentType: "text/event-stream",
      body: sseBody([{ id: "1", type: "draft.updated", ref_id: "d-1" }]),
    }),
  );
  await page.route("**/comm/drafts/current", (route) =>
    route.fulfill({
      json: {
        draft_id: "d-1",
        source_text: "厨房台面要擦",
        target_text: "Wipe the counter",
        event_type: "issue_request",
        level: "hard_standard",
        referenced_entries: [],
      },
    }),
  );

  let deleted = false;
  await page.route("**/comm/drafts/d-1", async (route) => {
    if (route.request().method() === "DELETE") {
      deleted = true;
      await route.fulfill({ status: 204, body: "" });
      return;
    }
    await route.fallback();
  });

  await page.goto("/record");
  await expect(page.getByText("Wipe the counter")).toBeVisible();
  await page.getByRole("button", { name: "取消" }).click();
  await expect.poll(() => deleted).toBe(true);
});

test("employee F2 voice loop: record → transcript confirm → draft confirm → send (E10-T05)", async ({
  page,
}) => {
  await stubAudioStack(page);

  // SSE phases: connection 1 stays idle; after the voice draft is created the
  // next (re)connection delivers transcript_ready; after the transcript is
  // confirmed the page refetches and the next connection delivers draft.updated
  // so the reviewable draft mounts.
  let ssePhase: "idle" | "transcript" | "updated" = "idle";
  await page.route("**/comm/stream*", (route) => {
    let body: string;
    if (ssePhase === "transcript") {
      body = sseBody([{ id: "2", type: "draft.transcript_ready", ref_id: "d-1" }]);
    } else if (ssePhase === "updated") {
      body = sseBody([{ id: "3", type: "draft.updated", ref_id: "d-1" }]);
    } else {
      body = ": idle\n\n";
    }
    return route.fulfill({ contentType: "text/event-stream", body });
  });

  // The current draft reflects the SSE phase: none → transcript-bearing →
  // reviewable.
  await page.route("**/comm/drafts/current", (route) => {
    if (ssePhase === "transcript") {
      return route.fulfill({
        json: {
          draft_id: "d-1",
          source_text: "厨房台面要擦",
          target_text: null,
          event_type: null,
          level: null,
          referenced_entries: [],
        },
      });
    }
    if (ssePhase === "updated") {
      return route.fulfill({
        json: {
          draft_id: "d-1",
          source_text: "厨房台面要擦",
          target_text: "Wipe the counter",
          event_type: "issue_request",
          level: "hard_standard",
          referenced_entries: [],
        },
      });
    }
    return route.fulfill({ status: 404, body: '{"detail":"no current draft"}' });
  });

  let voiceUploaded = false;
  await page.route("**/media/voice-upload-url", async (route) => {
    voiceUploaded = true;
    await route.fulfill({
      json: {
        upload_url: "https://oss.example.test/v",
        media_ref: "voice-ref-1",
        key: "k",
        expires_at: 9999999999,
      },
    });
  });
  // the direct upload is a PUT to the presigned URL — swallow it.
  await page.route("https://oss.example.test/**", (route) => route.fulfill({ status: 200 }));

  let voiceDraftCreated: unknown = null;
  await page.route("**/comm/drafts", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    voiceDraftCreated = route.request().postDataJSON();
    ssePhase = "transcript";
    await route.fulfill({ status: 202, json: { draft_id: "d-1", status: "transcribing" } });
  });

  let transcriptConfirmed: unknown = null;
  await page.route("**/comm/drafts/d-1/transcript-confirm", async (route) => {
    transcriptConfirmed = route.request().postDataJSON();
    ssePhase = "updated";
    await route.fulfill({ json: { draft_id: "d-1", status: "generating" } });
  });

  let sent: unknown = null;
  await page.route("**/comm/drafts/d-1/confirm", async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({ json: { draft_id: "d-1", status: "send_enqueued" } });
  });

  await page.goto("/record");

  // record → stop.
  await page.getByRole("button", { name: "录音" }).click();
  await page.getByRole("button", { name: "停止录音" }).click();
  await expect.poll(() => voiceDraftCreated).not.toBeNull();
  expect(voiceDraftCreated).toMatchObject({ media_ref: "voice-ref-1" });
  await expect.poll(() => voiceUploaded).toBe(true);

  // the SSE reconnection now delivers transcript_ready → transcript confirm.
  await expect(page.getByTestId("transcript-confirm")).toBeVisible();
  await page.getByRole("button", { name: "确认并生成" }).click();
  await expect.poll(() => transcriptConfirmed).not.toBeNull();

  // transcript-confirm was accepted → the draft is now reviewable (the SSE
  // route already flipped to "updated", so the page refetch returns it).

  // The draft review panel renders → 发送 goes through the single confirm gate.
  await expect(page.getByTestId("source-text")).toBeVisible();
  await page.getByRole("button", { name: "发送" }).click();
  await expect.poll(() => sent).not.toBeNull();
});
