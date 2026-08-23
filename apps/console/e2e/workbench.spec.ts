import { expect, test } from "@playwright/test";

import { authenticateAsOwner, sseBody } from "./stubs";

test.beforeEach(async ({ page }) => {
  await authenticateAsOwner(page);
  // quiet SSE by default (each spec overrides as needed).
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: ": idle\n\n" }),
  );
  await page.route("**/comm/threads", (route) => route.fulfill({ json: [] }));
  await page.route("**/comm/proposals/current", (route) =>
    route.fulfill({ status: 200, body: "null" }),
  );
  await page.route("**/summaries", (route) => route.fulfill({ json: [] }));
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

test("employer todo shows the sediment proposal and accepts it (publish flow)", async ({
  page,
}) => {
  await page.route("**/comm/proposals/current", (route) =>
    route.fulfill({
      json: {
        proposal_id: "p1",
        canonical_text: "厨房台面每日擦拭",
        reason: "防止油渍堆积",
        level: "hard_standard",
        layer: "l2_standard",
        event_id: "e1",
      },
    }),
  );
  await page.route("**/summaries", (route) => route.fulfill({ json: [] }));
  let accepted: unknown = null;
  await page.route("**/comm/proposals/p1/respond", async (route) => {
    accepted = route.request().postDataJSON();
    await route.fulfill({ status: 202, json: { status: "accepted", decision: "accept" } });
  });

  await page.goto("/comm");
  await expect(page.getByText("厨房台面每日擦拭")).toBeVisible();
  await page.getByRole("button", { name: "入库" }).click();
  await expect.poll(() => accepted).toMatchObject({ decision: "accept" });
});

test("draft review chips load referenced-entry details from the Web session endpoint", async ({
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
          confirmed_at: "2026-07-05T00:00:00Z",
        },
      ],
    }),
  );

  await page.goto("/comm");
  // The chip button renders from the entry detail; popover shows full text.
  await expect(page.getByRole("button", { name: "厨房台面每日擦拭" })).toBeVisible();
  await page.getByRole("button", { name: "厨房台面每日擦拭" }).click();
  await expect(page.getByText("原因：防止油渍堆积")).toBeVisible();
  await expect(page.getByText("对方共识：informed")).toBeVisible();
  await expect(page.getByText("确认时间：2026-07-05T00:00:00Z")).toBeVisible();
});
