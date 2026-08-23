import { expect, test } from "@playwright/test";

import { authenticateAsOwner } from "./stubs";

const MEMBERS = [
  {
    id: "h1",
    space_id: "s1",
    role: "helper",
    preferred_language: "en",
    wa_id: "+6591234567",
    status: "active",
  },
];

test.beforeEach(async ({ page }) => {
  await authenticateAsOwner(page);
  await page.route("**/me", (route) =>
    route.fulfill({
      json: {
        member_id: "m1",
        space_id: "s1",
        role: "owner",
        preferred_language: "zh",
        wa_bound: true,
      },
    }),
  );
  await page.route("http://localhost:8000/members", (route) =>
    route.fulfill({ json: MEMBERS }),
  );
  await page.route("http://localhost:8000/export/helper/h1", async (route) => {
    const method = route.request().method();
    if (method === "POST") {
      await route.fulfill({ status: 202, json: { status: "scheduled" } });
    } else {
      await route.fulfill({
        json: {
          status: "never",
          json_ref: null,
          pdf_ref: null,
          exported_at: null,
        },
      });
    }
  });
});

test("export page lists helpers, triggers an export, and never goes silent", async ({
  page,
}) => {
  await page.goto("/summaries/export");
  // The helper row renders with its number and the never state.
  await expect(page.getByText("+6591234567")).toBeVisible();
  await expect(page.getByText("未生成")).toBeVisible();

  // Triggering shows immediate scheduled feedback (no silent path).
  await page.getByTestId("export-h1").click();
  await expect(page.getByTestId("scheduled-h1")).toContainText("已排程");
});

test("export page shows download once the pack is ready", async ({ page }) => {
  await page.route("http://localhost:8000/export/helper/h1", (route) =>
    route.fulfill({
      json: {
        status: "ready",
        json_ref: "/tmp/exports/helper/h1.json",
        pdf_ref: "/tmp/exports/helper/h1.pdf",
        exported_at: "2026-07-05T00:00:00Z",
      },
    }),
  );
  await page.goto("/summaries/export");
  await expect(page.getByTestId("download-h1")).toHaveAttribute(
    "href",
    /\/export\/helper\/h1\/download/,
  );
  await expect(page.getByText("可下载")).toBeVisible();
});

test("no statistics or duration element on the export page", async ({ page }) => {
  await page.goto("/summaries/export");
  await expect(page.getByText("+6591234567")).toBeVisible();
  await expect(page.getByText(/统计|时长|评分|工分/)).toHaveCount(0);
});
