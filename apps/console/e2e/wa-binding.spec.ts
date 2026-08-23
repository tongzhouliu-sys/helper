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
        wa_bound: false,
      },
    }),
  );
});

test("wa-binding shows the unbound status and the two-step flow", async ({ page }) => {
  await page.route("**/auth/wa-binding/request", (route) =>
    route.fulfill({ json: { status: "otp_sent" } }),
  );
  await page.route("**/auth/wa-binding/confirm", (route) =>
    route.fulfill({ json: { status: "bound" } }),
  );
  await page.goto("/settings/wa-binding");
  await expect(page.getByText("未绑定")).toBeVisible();

  // Step 1: request OTP.
  await page.getByTestId("wa-phone").fill("+6591234567");
  await page.getByTestId("wa-send-code").click();
  await expect(page.getByTestId("wa-code")).toBeVisible();

  // Step 2: confirm.
  await page.getByTestId("wa-code").fill("123456");
  await page.getByTestId("wa-confirm").click();
  await expect(page.getByText("绑定成功！")).toBeVisible();
});

test("wa-binding shows the bound status when already linked", async ({ page }) => {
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
  await page.goto("/settings/wa-binding");
  await expect(page.getByText("已绑定")).toBeVisible();
  // No binding form when already bound.
  await expect(page.getByTestId("wa-phone")).toHaveCount(0);
});

test("anonymous visit to wa-binding redirects to login", async ({ page }) => {
  // No token → the Authenticated guard should bounce to /login.
  await page.addInitScript(() => {
    window.localStorage.removeItem("household_console_token");
  });
  await page.goto("/settings/wa-binding");
  await expect(page).toHaveURL(/\/login/);
});
