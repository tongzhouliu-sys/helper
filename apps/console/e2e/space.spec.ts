import { expect, test } from "@playwright/test";

import { authenticateAsOwner } from "./stubs";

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
});

test("space config loads, edits, and saves through the real API shape", async ({ page }) => {
  let patched: unknown = null;
  // The API base is localhost:8000; scope the stub to it so the page
  // navigation to /space is not intercepted by the same pattern.
  await page.route("http://localhost:8000/space", async (route) => {
    if (route.request().method() === "PATCH") {
      patched = route.request().postDataJSON();
      await route.fulfill({
        json: {
          id: "s1",
          canonical_language: "zh",
          language_set: ["zh", "tl"],
          config: {},
        },
      });
    } else {
      await route.fulfill({
        json: {
          id: "s1",
          canonical_language: "zh",
          language_set: ["zh", "en"],
          config: {},
        },
      });
    }
  });

  await page.goto("/space");
  // Language set renders checked for enabled languages.
  await expect(page.getByTestId("lang-zh")).toBeChecked();
  await expect(page.getByTestId("lang-en")).toBeChecked();
  await expect(page.getByTestId("lang-tl")).not.toBeChecked();

  // Enable tl and save.
  await page.getByTestId("lang-tl").check();
  await page.getByTestId("save-space").click();
  await expect(page.getByTestId("save-feedback")).toContainText("已保存");
  await expect.poll(() => patched).toMatchObject({ language_set: ["zh", "en", "tl"] });
  // No statistics element.
  await expect(page.getByText(/统计|时长|评分/)).toHaveCount(0);
});
