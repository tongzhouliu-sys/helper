import { expect, test } from "@playwright/test";

import { authenticateAsOwner } from "./stubs";

test.beforeEach(async ({ page }) => {
  await authenticateAsOwner(page);
  await page.route("**/comm/stream*", (route) =>
    route.fulfill({ contentType: "text/event-stream", body: ": idle\n\n" }),
  );
});

test("employee PWA shell shows exactly six nav items", async ({ page }) => {
  await page.goto("/inbox");
  const nav = page.getByTestId("helper-nav");
  await expect(nav).toBeVisible();
  await expect(nav.locator("a")).toHaveCount(6); // no seventh entry (G1)
});

test("employee answers a confirmation task (F2 confirmation)", async ({ page }) => {
  await page.route("**/comm/tasks", (route) =>
    route.fulfill({
      json: [
        {
          id: "task-1",
          strength: "option",
          payload: { buttons: [{ id: "confirm_understood", title: "明白" }] },
          entry_id: null,
          event_id: "e1",
        },
      ],
    }),
  );
  let answered: unknown = null;
  await page.route("**/comm/tasks/task-1/respond", async (route) => {
    answered = route.request().postDataJSON();
    await route.fulfill({ json: { status: "completed", understood: true } });
  });

  await page.goto("/tasks");
  await page.getByRole("button", { name: "明白" }).click();
  await expect.poll(() => answered).toMatchObject({ response_id: "confirm_understood" });
  await expect(page.getByTestId("task-done")).toBeVisible();
});
