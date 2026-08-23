import { expect, test } from "@playwright/test";

import { sseBody } from "./stubs";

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
