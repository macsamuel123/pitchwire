import { expect, test } from "@playwright/test";
import { BACKEND_URL } from "../playwright.config";

test("M3-C4: /leads loads against the real backend and every API call returns 2xx", async ({ page }) => {
  const statuses: Array<{ url: string; status: number }> = [];
  page.on("response", (response) => {
    if (response.url().startsWith(BACKEND_URL)) {
      statuses.push({ url: response.url(), status: response.status() });
    }
  });

  await page.goto("/leads");
  await expect(page.getByTestId("sidebar")).toBeVisible();
  await page.waitForLoadState("networkidle");

  expect(statuses.length).toBeGreaterThan(0);
  const failed = statuses.filter(({ status }) => status < 200 || status >= 300);
  expect(failed).toEqual([]);
});
