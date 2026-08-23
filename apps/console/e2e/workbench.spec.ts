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

test("timeline shows per-thread content, system share notice, and reports read", async ({
  page,
}) => {
  const threads = [
    {
      thread_id: "t-1",
      last_event_id: "e1",
      last_event_type: "issue_request",
      last_event_at: "2026-07-05T01:00:00Z",
      state: "delivered",
      last_event_preview: "厨房台面要擦",
    },
    {
      thread_id: "t-2",
      last_event_id: "e3",
      last_event_type: "recognition",
      last_event_at: "2026-07-05T02:00:00Z",
      state: "delivered",
      last_event_preview: "今天辛苦了",
    },
  ];
  await page.route("**/comm/threads", (route) => route.fulfill({ json: threads }));
  await page.route("**/comm/threads/t-1/events", (route) =>
    route.fulfill({
      json: [
        {
          id: "e1",
          thread_id: "t-1",
          event_type: "issue_request",
          level: "hard_standard",
          state: "delivered",
          initiator_id: "m1",
          delivered_at: "2026-07-05T01:00:00Z",
          related_entries: [],
          display_text: "厨房台面要擦",
          display_lang: "zh",
          media_refs: [],
        },
        {
          id: "e2",
          thread_id: "t-1",
          event_type: "system",
          level: null,
          state: "delivered",
          initiator_id: "m1",
          delivered_at: "2026-07-05T01:05:00Z",
          related_entries: [],
          display_text: "已向中介共享该线程",
          display_lang: "zh",
          media_refs: [],
        },
      ],
    }),
  );
  await page.route("**/comm/threads/t-2/events", (route) =>
    route.fulfill({
      json: [
        {
          id: "e3",
          thread_id: "t-2",
          event_type: "recognition",
          level: null,
          state: "delivered",
          initiator_id: "m1",
          delivered_at: "2026-07-05T02:00:00Z",
          related_entries: [],
          display_text: "今天辛苦了",
          display_lang: "zh",
          media_refs: [],
        },
      ],
    }),
  );
  const read = new Set<string>();
  await page.route("**/comm/events/*/read", async (route) => {
    const m = /\/comm\/events\/([^/]+)\/read/.exec(route.request().url());
    if (m) read.add(m[1]);
    await route.fulfill({ json: { status: "read" } });
  });

  await page.goto("/comm");
  // The most recent thread is selected by default and renders its body.
  await expect(page.getByTestId("event-body").filter({ hasText: "厨房台面要擦" })).toBeVisible();
  // The share notice is a system event on the timeline (G5 web landing point).
  await expect(page.getByText("已向中介共享该线程")).toBeVisible();
  // Switching threads swaps the timeline content.
  await page.getByTestId("thread-t-2").click();
  await expect(page.getByTestId("event-body").filter({ hasText: "今天辛苦了" })).toBeVisible();
  await expect(page.getByText("已向中介共享该线程")).not.toBeVisible();
  // Visible events are reported read once they enter the viewport.
  await page.getByTestId("event-body").filter({ hasText: "今天辛苦了" }).scrollIntoViewIfNeeded();
  await expect.poll(() => read.has("e3")).toBe(true);
});

test("Web read marks events read, cancelling the WhatsApp unread escalation", async ({
  page,
}) => {
  // A single delivered event in one thread: reading it on Web is what
  // cancels the WhatsApp unread escalation (V1.1 §2.2) server-side.
  const threads = [
    {
      thread_id: "t-1",
      last_event_id: "e1",
      last_event_type: "issue_request",
      last_event_at: "2026-07-05T01:00:00Z",
      state: "delivered",
      last_event_preview: "厨房台面要擦",
    },
  ];
  await page.route("**/comm/threads", (route) => route.fulfill({ json: threads }));
  await page.route("**/comm/threads/t-1/events", (route) =>
    route.fulfill({
      json: [
        {
          id: "e1",
          thread_id: "t-1",
          event_type: "issue_request",
          level: "hard_standard",
          state: "delivered",
          initiator_id: "m1",
          delivered_at: "2026-07-05T01:00:00Z",
          related_entries: [],
          display_text: "厨房台面要擦",
          display_lang: "zh",
          media_refs: [],
        },
      ],
    }),
  );
  const read = new Set<string>();
  await page.route("**/comm/events/*/read", async (route) => {
    const m = /\/comm\/events\/([^/]+)\/read/.exec(route.request().url());
    if (m) read.add(m[1]);
    await route.fulfill({ json: { status: "read" } });
  });

  await page.goto("/comm");
  await expect(page.getByTestId("event-body").filter({ hasText: "厨房台面要擦" })).toBeVisible();
  // the delivered event enters the viewport and is reported read.
  await expect.poll(() => read.has("e1")).toBe(true);
});

