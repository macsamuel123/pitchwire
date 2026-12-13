import { expect, test } from "@playwright/test";
import { BACKEND_URL } from "../playwright.config";

test("M3-C4 / M4-C5: /leads loads through the proxy and every API call returns 2xx", async ({ page }) => {
  const statuses: Array<{ url: string; status: number }> = [];
  const direct: string[] = [];
  page.on("response", (response) => {
    const url = response.url();
    if (url.includes("/api/backend/")) statuses.push({ url, status: response.status() });
    if (url.startsWith(BACKEND_URL)) direct.push(url);
  });

  await page.goto("/leads");
  await expect(page.getByTestId("sidebar")).toBeVisible();
  await page.waitForLoadState("networkidle");

  expect(statuses.length).toBeGreaterThan(0);
  expect(statuses.filter(({ status }) => status < 200 || status >= 300)).toEqual([]);
  // The browser only ever talks to the same-origin proxy.
  expect(direct).toEqual([]);
});

test("M4-C5: the backend rejects a direct call without the token", async ({ request }) => {
  const response = await request.get(`${BACKEND_URL}/leads/`);
  expect(response.status()).toBe(401);
  expect((await request.get(`${BACKEND_URL}/health`)).status()).toBe(200);
});
