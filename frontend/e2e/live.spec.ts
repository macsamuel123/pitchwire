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

test("M20-C1 / M20-C5: a CSV import goes through the proxy, and Verify checks the contact", async ({ page }) => {
  await page.goto("/leads");
  await page.getByRole("button", { name: "Import" }).click();
  await page.getByTestId("import-file").setInputFiles("e2e/fixtures/import-sample.csv");
  await page.getByRole("button", { name: "Import", exact: true }).last().click();
  const result = page.getByTestId("import-result");
  await expect(result.getByTestId("import-rejected")).toHaveText("3");
  await expect(result.getByTestId("import-created")).not.toHaveText("0");
  await page.getByRole("button", { name: "Done" }).click();

  await page.getByRole("link", { name: "Lionsgate Patrol Example" }).first().click();
  await expect(page.getByText("jordan@lionsgate-patrol.example")).toBeVisible();
  // The pipeline verified the provided contact in the background; Verify checks it again.
  await page.getByTestId("verify-email").click();
  await expect(page.getByTestId("verification-badge")).toHaveAttribute("data-status", "valid");
});

test("M33-C1: a setting saved in Settings is still there after a reload (real backend)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#targeting");
  const titles = page.getByTestId("job-titles");
  await titles.getByRole("textbox").fill("Returns Manager");
  await titles.getByRole("textbox").press("Enter");
  await page.getByTestId("save").click();
  await expect(page.getByTestId("saved")).toBeVisible();
  await page.reload();
  await expect(page.getByTestId("job-titles").getByTestId("list-chip").last()).toContainText("Returns Manager");

  // The backend refuses an invalid save and the page says why.
  await page.getByTestId("tab-company").click();
  await page.getByTestId("sender-email").fill("not-an-email");
  await page.getByTestId("save").click();
  await expect(page.getByTestId("save-bar")).toContainText("valid sender email");
});
