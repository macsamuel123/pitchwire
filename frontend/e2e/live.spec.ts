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

test("M7-C9: the sidebar shows the consultancy from config.demo via /config/public", async ({ page }) => {
  const configCalls: number[] = [];
  page.on("response", (response) => {
    if (response.url().includes("/api/backend/config/public")) configCalls.push(response.status());
  });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.getByTestId("sidebar")).toContainText("Harborline Analytics");
  expect(configCalls).toEqual([200]);
});

test("M11-C6: a lead scored with the fake model shows its breakdown", async ({ page }) => {
  const created = await page.request.post("/api/backend/leads/", {
    data: {
      company_name: "Live Score Co",
      job_title: "Inventory Analyst",
      raw_jd: "Safety stock is set by hand for every SKU.",
    },
  });
  expect(created.status()).toBe(201);
  const { id } = await created.json();

  await page.goto(`/leads/${id}`);
  const card = page.getByTestId("score-card");
  await expect(card).toContainText("Not scored");
  await card.getByRole("button", { name: "Score lead" }).click();
  await expect(card.getByTestId("score-dimension")).toHaveCount(5);
  await expect(card.getByTestId("score-pack")).toHaveText("Operations analytics maturity");
  await expect(card.getByTestId("score-total")).toContainText("Developing");
  await expect(card.getByTestId("score-gaps")).toContainText("integrated model");

  await page.reload();
  await expect(page.getByTestId("score-card").getByTestId("score-dimension")).toHaveCount(5);
});
