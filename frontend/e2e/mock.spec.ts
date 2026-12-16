import { devices, expect, test } from "@playwright/test";

const PAGES = [
  { path: "/", name: "dashboard" },
  { path: "/leads", name: "leads" },
  { path: "/leads/1", name: "lead-detail" },
  { path: "/capabilities", name: "capabilities" },
  { path: "/noise-gate", name: "noise-gate" },
  { path: "/outreach", name: "outreach" },
  { path: "/settings", name: "settings" },
  { path: "/spend", name: "spend" },
];

const SHOTS = "e2e/__screenshots__";

for (const { path, name } of PAGES) {
  test(`M3-C3 / M5-C4 / M7-C10: ${path} renders on mock data (desktop and phone)`, async ({ page, browser, baseURL }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(path);
    await expect(page.getByTestId("sidebar")).toBeVisible();
    await page.waitForLoadState("networkidle");
    await page.screenshot({ path: `${SHOTS}/${name}-desktop.png`, fullPage: true });

    const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
    const phonePage = await phone.newPage();
    await phonePage.goto(path);
    // The sidebar is desktop-only by design; phones navigate with the bottom bar.
    await expect(phonePage.getByTestId("bottom-nav")).toBeVisible();
    await phonePage.waitForLoadState("networkidle");
    await phonePage.screenshot({ path: `${SHOTS}/${name}-phone.png`, fullPage: true });
    await phone.close();
  });
}

test("M5-C1: /spend shows today, 7 days, caps and the by-feature table", async ({ page }) => {
  await page.goto("/spend");
  const stats = page.getByTestId("spend-stats");
  await expect(stats.getByText("Spent today")).toBeVisible();
  await expect(stats.getByText("$0.41")).toBeVisible();
  await expect(stats.getByText("Last 7 days")).toBeVisible();
  await expect(stats.getByText("$3.17")).toBeVisible();
  await expect(stats.getByText("Left today of $10.00")).toBeVisible();
  await expect(stats.getByText("Cap per run")).toBeVisible();
  await expect(page.getByTestId("spend-by-feature").getByText("deck_html")).toBeVisible();
});

test("M5-C4: the sidebar has a Spend link", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.getByTestId("sidebar").getByRole("link", { name: "Spend" }).click();
  await expect(page).toHaveURL(/\/spend$/);
  await expect(page.getByRole("heading", { name: "Spend" })).toBeVisible();
});

test("M5-C4: the bottom nav has a Spend link", async ({ browser, baseURL }) => {
  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const page = await phone.newPage();
  await page.goto("/");
  await page.getByTestId("bottom-nav").getByRole("link", { name: "Spend" }).click();
  await expect(page).toHaveURL(/\/spend$/);
  await phone.close();
});

test("M7-C2 / M7-C7: sidebar shows Pitchwire and the consultancy from config; title is Pitchwire", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page).toHaveTitle("Pitchwire");
  const sidebar = page.getByTestId("sidebar");
  await expect(sidebar.getByTestId("product-name")).toHaveText("Pitchwire");
  await expect(sidebar).toContainText("Harborline Analytics");
  await expect(sidebar).toContainText("Operations and supply-chain analytics for distributors and 3PLs");
});

test("M7-C4: signal badges have a real background colour", async ({ page }) => {
  await page.goto("/leads");
  const badge = page.getByTestId("signal-badge").first();
  await expect(badge).toBeVisible();
  const background = await badge.evaluate((el) => getComputedStyle(el).backgroundColor);
  expect(background).not.toBe("rgba(0, 0, 0, 0)");
  expect(background).not.toBe("transparent");
});

test("M7-C6: dashboard and lead detail use the scoring labels from config", async ({ page }) => {
  for (const path of ["/", "/leads/1"]) {
    await page.goto(path);
    const card = page.getByTestId("score-card");
    await expect(card.getByRole("heading", { name: "Ops maturity" })).toBeVisible();
    for (const label of ["Data integration", "Reporting automation", "Analytics team"]) {
      await expect(card).toContainText(label);
    }
  }
});

test("M11-C1: a scored lead shows the pack, a bar per dimension, total, tier and gaps", async ({ page }) => {
  await page.goto("/leads/1");
  const card = page.getByTestId("score-card");
  await expect(card.getByTestId("score-pack")).toHaveText("Operations analytics maturity");
  await expect(card.getByTestId("score-dimension")).toHaveCount(5);
  for (const label of ["Data integration", "Reporting automation", "Forecasting capability", "Inventory control", "Analytics team"]) {
    await expect(card).toContainText(label);
  }
  await expect(card.getByTestId("score-total")).toContainText("45");
  await expect(card.getByTestId("score-total")).toContainText("Developing");
  await expect(card.getByTestId("score-gaps")).toContainText(
    "Start with one integrated model of warehouse and order data.",
  );
});

test("M11-C1: an unscored lead says Not scored until it is scored", async ({ page }) => {
  await page.goto("/leads/2");
  const card = page.getByTestId("score-card");
  await expect(card).toContainText("Not scored");
  await expect(card.getByTestId("score-dimension")).toHaveCount(0);
  await card.getByRole("button", { name: "Score lead" }).click();
  await expect(card.getByTestId("score-dimension")).toHaveCount(5);
  await expect(card).not.toContainText("Not scored");
});

test("M14-C1: lead detail shows every stage, and Retry fixes a failed one", async ({ page }) => {
  await page.goto("/leads/2");
  const stages = page.getByTestId("stage-list");
  for (const stage of ["search", "noise_gate", "scoring", "contact", "pitch"]) {
    await expect(stages.getByTestId(`stage-${stage}`)).toBeVisible();
  }
  const contact = stages.getByTestId("stage-contact");
  await expect(contact.getByTestId("stage-status")).toHaveText("failed");
  await expect(contact).toContainText("Apollo returned HTTP 429");
  await contact.getByRole("button", { name: "Retry" }).click();
  await expect(contact.getByTestId("stage-status")).toHaveText("done");
  await expect(contact.getByRole("button", { name: "Retry" })).toHaveCount(0);
});

test("M14-C1: only the actions legal from the status are enabled", async ({ page }) => {
  await page.goto("/leads/1"); // DRAFT
  const actions = page.getByTestId("lead-actions");
  await expect(actions.getByTestId("action-approve")).toBeEnabled();
  await expect(actions.getByTestId("action-reject")).toBeEnabled();
  await expect(actions.getByTestId("action-send")).toBeDisabled();

  await page.goto("/leads/3"); // APPROVED
  await expect(actions.getByTestId("action-approve")).toBeDisabled();
  await expect(actions.getByTestId("action-reject")).toBeDisabled();

  await page.goto("/leads/5"); // REJECTED
  for (const id of ["action-approve", "action-reject", "action-send"]) {
    await expect(actions.getByTestId(id)).toBeDisabled();
  }
});

test("M14-C1: settings shows the latest search run", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByTestId("last-run")).toContainText("Run #1");
  await expect(page.getByTestId("last-run-status")).toHaveText("completed");
});

test("M14-C1: on a phone, open the list, open a lead and approve it", async ({ browser, baseURL }) => {
  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const page = await phone.newPage();
  await page.goto("/leads");
  await page.getByRole("link", { name: "Riverbend Foods Distribution" }).first().click();
  await expect(page).toHaveURL(/\/leads\/1$/);
  const approve = page.getByTestId("lead-actions").getByTestId("action-approve");
  await approve.scrollIntoViewIfNeeded();
  await approve.click();
  await expect(page.getByText("Approved — ready to send").first()).toBeVisible();
  await expect(approve).toBeDisabled();
  await phone.close();
});

test("M14-C7: the lead list pages through results", async ({ page }) => {
  await page.goto("/leads");
  const pager = page.getByTestId("lead-pager");
  await expect(pager.getByTestId("lead-page-label")).toHaveText("Page 1 of 2 · 25 leads");
  await pager.getByRole("button", { name: "Next" }).click();
  await expect(pager.getByTestId("lead-page-label")).toHaveText("Page 2 of 2 · 25 leads");
  await expect(page.getByText("Example Distributor 20")).toBeVisible();
  await expect(pager.getByRole("button", { name: "Next" })).toBeDisabled();
});

test("M15-C1: the compliance panel lists every rule, previews the footer and gates Send", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/leads/3"); // APPROVED, with a contact email
  const panel = page.getByTestId("compliance-panel");
  await expect(panel).toContainText("all rules pass");
  await expect(panel.getByTestId("compliance-rule")).toHaveCount(6);
  await panel.getByText("Preview the final message").click();
  await expect(panel.getByTestId("final-message")).toContainText("within 10 business days");
  await expect(page.getByTestId("lead-actions").getByTestId("action-send")).toBeEnabled();
  await page.waitForLoadState("networkidle");
  await panel.scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${SHOTS}/compliance-pass-desktop.png`, fullPage: true });

  await page.getByPlaceholder("Subject line").fill("FWD: carrier scorecards");
  await expect(panel.getByTestId("send-blocked")).toContainText("Forbidden phrase");
  await expect(page.getByTestId("lead-actions").getByTestId("action-send")).toBeDisabled();
  await expect(page.getByRole("button", { name: "Send Pitch Email" })).toBeDisabled();
  await page.screenshot({ path: `${SHOTS}/compliance-fail-desktop.png`, fullPage: true });

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/leads/3");
  await expect(phonePage.getByTestId("compliance-panel")).toContainText("all rules pass");
  await phonePage.screenshot({ path: `${SHOTS}/compliance-pass-phone.png`, fullPage: true });
  await phonePage.getByPlaceholder("Subject line").fill("RE: carrier scorecards");
  await expect(phonePage.getByTestId("send-blocked")).toBeVisible();
  await phonePage.screenshot({ path: `${SHOTS}/compliance-fail-phone.png`, fullPage: true });
  await phone.close();
});
