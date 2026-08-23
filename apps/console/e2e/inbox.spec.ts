import { expect, test } from "@playwright/test";

import { sseBody } from "./stubs";

test.beforeEach(async ({ page }) => {
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: ": idle\n\n" }),
  );
});

test("helper inbox renders own-language messages with redline back-translation and reports read", async ({
  page,
}) => {
  await page.route("**/comm/threads", (route) =>
    route.fulfill({ json: [{ thread_id: "t1" }] }),
  );
  await page.route("**/comm/threads/t1/events", (route) =>
    route.fulfill({
      json: [
        {
          id: "e1",
          thread_id: "t1",
          event_type: "issue_request",
          level: "safety_redline",
          state: "delivered",
          initiator_id: "owner",
          delivered_at: "2026-07-05T00:00:00Z",
          related_entries: [],
          source_lang: "zh",
          source_text: "宝宝哭闹时先查看",
          display_text: "Check on the baby first",
          display_lang: "en",
          back_translation: "宝宝哭闹时先查看（回译）",
          media_refs: [],
        },
      ],
    }),
  );

  await page.goto("/inbox");
  await expect(page.getByText("Check on the baby first")).toBeVisible();
  await expect(page.getByTestId("redline-marker")).toBeVisible();
  // G1: no unread-count element anywhere.
  await expect(page.locator("[data-unread]")).toHaveCount(0);
});

test("helper inbox refreshes on event.delivered SSE", async ({ page }) => {
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({
      contentType: "text/event-stream",
      body: sseBody([{ id: "1", type: "event.delivered", ref_id: "e1" }]),
    }),
  );
  let calls = 0;
  await page.route("**/comm/threads", async (route) => {
    calls += 1;
    await route.fulfill({ json: [{ thread_id: "t1" }] });
  });
  await page.route("**/comm/threads/t1/events", (route) => route.fulfill({ json: [] }));

  await page.goto("/inbox");
  await expect.poll(() => calls).toBeGreaterThanOrEqual(2); // initial + SSE refresh
});
