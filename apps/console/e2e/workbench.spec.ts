import { expect, test } from "@playwright/test";

import { authenticateAsOwner, sseBody } from "./stubs";

test.beforeEach(async ({ page }) => {
  await authenticateAsOwner(page);
  // quiet SSE by default (each spec overrides as needed).
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: ": idle\n\n" }),
  );
  await page.route("**/comm/threads", (route) => route.fulfill({ json: [] }));
});

test("employer lands in the workbench and composes (F1 entry)", async ({ page }) => {
  let createdBody: unknown = null;
  await page.route("**/comm/drafts", async (route) => {
    createdBody = route.request().postDataJSON();
    await route.fulfill({ status: 202, json: { draft_id: "d-1", status: "generating" } });
  });

  await page.goto("/comm");
  // equal-weight event kinds are all present.
  await expect(page.getByRole("button", { name: "认可" })).toBeVisible();
  await page.getByLabel("自由输入").fill("厨房台面要每天擦");
  await page.getByRole("button", { name: "提交" }).click();

  await expect.poll(() => createdBody).not.toBeNull();
  expect(createdBody).toMatchObject({ text: "厨房台面要每天擦", event_type: "issue_request" });
});

test("WhatsApp-drafted draft is confirmable on Web (cross-channel)", async ({ page }) => {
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
  let confirmed = false;
  await page.route("**/comm/drafts/d-1/confirm", async (route) => {
    confirmed = true;
    await route.fulfill({ json: { draft_id: "d-1", status: "send_enqueued" } });
  });

  await page.goto("/comm");
  await expect(page.getByText("Wipe the counter")).toBeVisible();
  await page.getByRole("button", { name: "发送" }).click();
  await expect.poll(() => confirmed).toBe(true);
});
