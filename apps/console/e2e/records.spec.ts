import { expect, test } from "@playwright/test";

import { authenticateAsOwner } from "./stubs";

test.beforeEach(async ({ page }) => {
  await authenticateAsOwner(page);
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: ": idle\n\n" }),
  );
});

test("my records render body text and offer the self-service export download", async ({
  page,
}) => {
  await page.route("**/comm/threads", (route) =>
    route.fulfill({
      json: [
        {
          thread_id: "t-1",
          last_event_id: "e1",
          last_event_type: "issue_request",
          last_event_at: "2026-07-05T00:00:00Z",
          state: "delivered",
          last_event_preview: "厨房台面要擦",
        },
      ],
    }),
  );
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
          delivered_at: "2026-07-05T00:00:00Z",
          related_entries: [],
          display_text: "厨房台面要擦",
          display_lang: "zh",
          media_refs: [],
        },
      ],
    }),
  );
  await page.route("**/me/export", async (route) => {
    if (route.request().method() === "POST") {
      await route.fulfill({ status: 202, json: { status: "export_enqueued" } });
    } else {
      await route.fulfill({
        json: {
          status: "ready",
          json_ref: "/tmp/exports/helper/x.json",
          pdf_ref: "/tmp/exports/helper/x.pdf",
          exported_at: "2026-07-05T00:00:00Z",
        },
      });
    }
  });

  await page.goto("/records");
  // Body text renders (not just the event type).
  await expect(page.getByTestId("record-body").filter({ hasText: "厨房台面要擦" })).toBeVisible();
  // The export pack is downloadable once ready.
  const download = page.getByTestId("export-download");
  await expect(download).toBeVisible();
  await expect(download).toHaveAttribute("href", /\/me\/export\/download/);
  // No evaluation element.
  await expect(page.getByText(/评分|工分|时长/)).toHaveCount(0);
});

test("my records request an export through the single trigger", async ({ page }) => {
  await page.route("**/comm/threads", (route) => route.fulfill({ json: [] }));
  let enqueued = false;
  await page.route("**/me/export", async (route) => {
    if (route.request().method() === "POST") {
      enqueued = true;
      await route.fulfill({ status: 202, json: { status: "export_enqueued" } });
    } else {
      await route.fulfill({ json: { status: "never" } });
    }
  });

  await page.goto("/records");
  await page.getByTestId("request-export").click();
  await expect.poll(() => enqueued).toBe(true);
  await expect(page.getByTestId("export-status")).toContainText("导出已申请");
});
