import { devices, expect, test } from "@playwright/test";

const PAGES = [
  { path: "/", name: "dashboard" },
  { path: "/leads", name: "leads" },
  { path: "/signals", name: "signal-feed" },
  { path: "/leads/1", name: "lead-detail" },
  { path: "/capabilities", name: "capabilities" },
  { path: "/noise-gate", name: "noise-gate" },
  { path: "/outreach", name: "outreach" },
  { path: "/content", name: "content" },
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
  await expect(panel.getByTestId("compliance-rule")).toHaveCount(7);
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

test("M20-C5: import a CSV and see created, duplicate and rejected rows", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/leads");
  await page.getByRole("button", { name: "Import" }).click();
  await page.getByTestId("import-file").setInputFiles("e2e/fixtures/import-sample.csv");
  await expect(page.getByText("import-sample.csv")).toBeVisible();
  await page.getByRole("button", { name: "Import", exact: true }).last().click();
  const result = page.getByTestId("import-result");
  await expect(result.getByTestId("import-created")).toHaveText("2");
  await expect(result.getByTestId("import-skipped")).toHaveText("1");
  await expect(result.getByTestId("import-rejected")).toHaveText("3");
  await expect(result.getByTestId("import-rejections")).toContainText("Row 5");
  await expect(result.getByTestId("import-rejections")).toContainText("Not an email address");
  await page.screenshot({ path: `${SHOTS}/import-desktop.png`, fullPage: true });
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByText("Lionsgate Patrol Example")).toBeVisible();

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/leads");
  await phonePage.getByRole("button", { name: "Import" }).click();
  await phonePage.getByTestId("import-file").setInputFiles("e2e/fixtures/import-sample.csv");
  await phonePage.getByRole("button", { name: "Import", exact: true }).last().click();
  await expect(phonePage.getByTestId("import-result")).toBeVisible();
  await phonePage.screenshot({ path: `${SHOTS}/import-phone.png` });
  await phone.close();
});

test("M20-C5: the lead page shows whether the email is verified, and Verify checks it", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/leads/3");
  await expect(page.getByTestId("verification-badge")).toHaveAttribute("data-status", "valid");

  await page.goto("/leads/4");
  const badge = page.getByTestId("verification-badge");
  await expect(badge).toHaveText("Not checked");
  await page.getByTestId("verify-email").click();
  await expect(badge).toHaveAttribute("data-status", "valid");
  await expect(badge).toHaveText("Verified");
  await page.screenshot({ path: `${SHOTS}/verification-desktop.png`, fullPage: true });

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/leads/4");
  await expect(phonePage.getByTestId("verification-badge")).toHaveText("Not checked");
  await phonePage.screenshot({ path: `${SHOTS}/verification-phone.png`, fullPage: true });
  await phone.close();
});

test("M20-C4: an unverified recipient blocks Send in the compliance panel", async ({ page }) => {
  await page.goto("/leads/3");
  const panel = page.getByTestId("compliance-panel");
  await expect(panel).toContainText("all rules pass");
  await page.getByPlaceholder("Recipient email").fill("someone-else@pacific-crossdock.example");
  await expect(panel.getByTestId("send-blocked")).toContainText("has never been verified");
  await expect(page.getByTestId("lead-actions").getByTestId("action-send")).toBeDisabled();
});

test("M21-C7: follow-ups due can be read in thread, edited, approved, and a sequence stopped", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/outreach");
  const queue = page.getByTestId("followup-queue");
  await expect(queue.getByTestId("followup-card")).toHaveCount(2);
  await expect(queue).toContainText("Follow-up 1 of 2");
  await expect(queue).toContainText("Re: Night-shift cover at Example Distributor 1");

  const second = queue.getByTestId("followup-card").nth(1);
  await second.getByTestId("toggle-thread").click();
  await expect(second.getByTestId("thread")).toContainText("First email");
  await page.screenshot({ path: `${SHOTS}/followups-desktop.png`, fullPage: true });

  const first = queue.getByTestId("followup-card").first();
  await first.getByTestId("followup-text").fill("Hi Riley, a short summary instead of a call?\n\nAvery");
  await first.getByTestId("approve-followup").click();
  await expect(queue.getByTestId("followup-card")).toHaveCount(1);

  await queue.getByTestId("followup-card").first().getByTestId("stop-sequence").click();
  await expect(queue.getByTestId("followups-empty")).toBeVisible();

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/outreach");
  await expect(phonePage.getByTestId("followup-card")).toHaveCount(2);
  await phonePage.screenshot({ path: `${SHOTS}/followups-phone.png`, fullPage: true });
  await phone.close();
});

test("M21-C7: a sent lead shows its sequence timeline and can be stopped", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/leads/7");
  const timeline = page.getByTestId("sequence-timeline");
  const steps = timeline.getByTestId("sequence-step");
  await expect(steps).toHaveCount(3);
  await expect(steps.nth(0)).toHaveAttribute("data-status", "sent");
  await expect(steps.nth(1)).toHaveAttribute("data-status", "sent");
  await expect(steps.nth(2)).toHaveAttribute("data-status", "drafted");
  await page.screenshot({ path: `${SHOTS}/sequence-desktop.png`, fullPage: true });

  await timeline.getByTestId("timeline-stop").click();
  await expect(timeline.getByTestId("sequence-stopped")).toContainText("you stopped it");
  await expect(steps.nth(2)).toHaveAttribute("data-status", "cancelled");

  await page.goto("/leads/1");
  await expect(page.getByTestId("sequence-timeline")).toHaveCount(0);

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/leads/6");
  await expect(phonePage.getByTestId("sequence-timeline")).toBeVisible();
  await phonePage.screenshot({ path: `${SHOTS}/sequence-phone.png`, fullPage: true });
  await phone.close();
});

test("M22-C6: replies show interested first, the nav counts unread ones, and a category can be changed", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const outreachLink = page.getByTestId("sidebar").locator('a[href="/outreach"]');
  await expect(outreachLink).toContainText("2");

  await page.goto("/outreach");
  const panel = page.getByTestId("replies-panel");
  const rows = panel.getByTestId("reply-row");
  await expect(rows).toHaveCount(4);
  await expect(rows.nth(0)).toHaveAttribute("data-category", "interested");
  await expect(rows.nth(1)).toHaveAttribute("data-category", "referral");
  await expect(panel.getByTestId("needs-review")).toHaveCount(1);
  await page.screenshot({ path: `${SHOTS}/replies-desktop.png`, fullPage: true });

  // Opening an unread reply marks it read
  await rows.nth(0).getByTestId("reply-toggle").click();
  await expect(rows.nth(0)).toHaveAttribute("data-unread", "false");

  // Correcting a category: "other" → "unsubscribe"
  const review = panel.locator('[data-testid="reply-row"][data-category="other"]');
  await review.getByTestId("category-picker").selectOption("unsubscribe");
  await expect(panel.locator('[data-testid="reply-row"][data-category="unsubscribe"]')).toHaveCount(1);
  await expect(panel.getByTestId("needs-review")).toHaveCount(0);

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/");
  // The badge shows on other pages, not on Outreach itself
  await expect(phonePage.getByTestId("bottom-nav").locator('a[href="/outreach"]')).toContainText("2");
  await phonePage.goto("/outreach");
  await expect(phonePage.getByTestId("reply-row")).toHaveCount(4);
  await phonePage.screenshot({ path: `${SHOTS}/replies-phone.png`, fullPage: true });
  await phone.close();
});

test("M23-C8: a research brief can be edited and approved, with every claim linked to its source", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/leads/1");
  const panel = page.getByTestId("research-panel");
  await expect(panel).toHaveAttribute("data-status", "draft");
  await expect(panel.getByTestId("research-claim")).toHaveCount(3);
  await expect(panel.getByRole("link", { name: "news.example" })).toHaveAttribute("href", /news\.example/);
  await expect(page.getByTestId("stage-research").getByTestId("stage-status")).toHaveText("done");
  await page.screenshot({ path: `${SHOTS}/research-desktop.png`, fullPage: true });

  // Remove a claim, edit the angle, approve
  await panel.getByTestId("remove-claim").nth(2).click();
  await expect(panel.getByTestId("research-claim").nth(2)).toHaveAttribute("data-removed", "true");
  await panel.getByTestId("research-angle").fill("Night shifts at the new warehouse");
  await panel.getByTestId("approve-research").click();
  await expect(panel).toHaveAttribute("data-status", "approved");
  await expect(panel.getByTestId("research-claim")).toHaveCount(2);
  await expect(panel).toContainText("Night shifts at the new warehouse");
  await expect(panel.getByTestId("approve-research")).toHaveCount(0);

  // A lead with no brief shows no panel
  await page.goto("/leads/2");
  await expect(page.getByTestId("research-panel")).toHaveCount(0);
  await expect(page.getByTestId("stage-research").getByTestId("stage-status")).toHaveText("skipped");

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/leads/1");
  await expect(phonePage.getByTestId("research-panel")).toBeVisible();
  await phonePage.getByTestId("research-panel").scrollIntoViewIfNeeded();
  await phonePage.screenshot({ path: `${SHOTS}/research-phone.png`, fullPage: true });
  await phone.close();
});

test("M24-C5: draft, edit and approve a post on mock data", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/content");
  await expect(page.getByRole("heading", { name: "Content", exact: true })).toBeVisible();
  const editor = page.getByTestId("post-editor");
  await expect(editor).toHaveAttribute("data-status", "draft");
  // From M44 a post is drafted through the content assistant.
  await page.getByTestId("chat-suggestion").filter({ hasText: "Draft a post" }).click();
  await expect(page.getByTestId("post-row")).toHaveCount(3);
  await page.getByTestId("chat-open-post").click();
  await page.getByTestId("post-title").fill("An edited title");
  await expect(page.getByTestId("post-approve")).toBeDisabled(); // unsaved edits block approval
  await page.getByTestId("post-save").click();
  await expect(page.getByTestId("post-approve")).toBeEnabled();
  await page.getByTestId("post-approve").click();
  await expect(editor).toHaveAttribute("data-status", "approved");
  await expect(page.getByTestId("post-status")).toHaveText("Approved");
});

test("M49-C5: buying signals show on the Overview, the lead cards and the lead page (mock)", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const fresh = page.getByTestId("fresh-signals");
  await expect(fresh.getByTestId("fresh-signal")).toHaveCount(8);
  await expect(fresh.getByTestId("fresh-signal").first()).toContainText("Northwind Cold Chain");
  await fresh.getByTestId("signals-refresh").click();
  await expect(fresh.getByTestId("signals-refresh-result")).toContainText("Found 11");
  await page.screenshot({ path: `${SHOTS}/overview-signals-desktop.png` });

  await page.goto("/leads");
  const riverbend = page.locator(".apple-card", { hasText: "Riverbend Foods Distribution" }).first();
  await expect(riverbend.getByTestId("warmth-chip")).toHaveAttribute("data-tier", "hot");
  await expect(riverbend.getByTestId("warmth-chip")).toContainText("4 signals");

  await page.goto("/leads/1");
  const panel = page.getByTestId("buying-signals");
  await expect(panel.getByTestId("buying-signal")).toHaveCount(4);
  await expect(panel.getByTestId("buying-signal").first()).toHaveAttribute("data-kind", "post_engagement");
  await expect(panel).toContainText("Raised a $14M Series B");
  await panel.scrollIntoViewIfNeeded();
  await panel.screenshot({ path: `${SHOTS}/lead-signals-desktop.png` });

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/leads/1");
  await phonePage.getByTestId("buying-signals").scrollIntoViewIfNeeded();
  await phonePage.getByTestId("buying-signals").screenshot({ path: `${SHOTS}/lead-signals-phone.png` });
  await phone.close();
});

test("M49-C4: the signal feed lists new signals and puts one into the pipeline (mock)", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.getByTestId("fresh-signals-feed").click();
  await expect(page).toHaveURL(/\/signals$/);
  const items = page.getByTestId("feed-item");
  await expect(items).toHaveCount(4); // the new ones: Northwind, Lakeshore (two), Cascade
  await expect(items.first()).toContainText("Northwind Cold Chain");
  await page.screenshot({ path: `${SHOTS}/signals-desktop.png`, fullPage: true });

  // Filter by kind.
  await page.getByTestId("feed-kind").filter({ hasText: "Funding" }).click();
  await expect(items).toHaveCount(1);
  await page.getByTestId("feed-kind").filter({ hasText: "All kinds" }).click();

  // Add one to the pipeline: it leaves "New", shows under "In pipeline" with a link to its lead.
  const northwind = items.filter({ hasText: "Northwind Cold Chain" });
  await northwind.getByTestId("feed-add").click();
  await expect(items).toHaveCount(3);
  await page.getByTestId("feed-status").selectOption("in_pipeline");
  const added = items.filter({ hasText: "Northwind Cold Chain" });
  await added.getByTestId("feed-open-lead").click();
  await expect(page).toHaveURL(/\/leads\/\d+$/);
  await expect(page.getByTestId("buying-signals")).toContainText("Raised a $6M seed round");

  // Dismiss another (client-side navigation keeps the mock state).
  await page.getByRole("link", { name: "Signal Feed" }).click();
  await items.filter({ hasText: "Cascade Parts Wholesale" }).getByTestId("feed-dismiss").click();
  await expect(items).toHaveCount(2);

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/signals");
  await expect(phonePage.getByTestId("feed-item").first()).toBeVisible();
  await phonePage.screenshot({ path: `${SHOTS}/signals-phone.png` });
  await phone.close();
});

test("M51-C2: post engagers are imported from a pasted list and show in the feed (mock)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.getByRole("link", { name: "Signal Feed" }).click();
  await page.getByTestId("engagers-open").click();
  await page.getByTestId("engagers-text").fill(
    [
      "name,headline,company,profile url,engagement",
      "Alex Rivera,Head of Operations,Harbourline Freight Example,https://social.example/in/alex-rivera,comment",
      "Sam Lee,Founder,,https://social.example/in/sam-lee,like",
    ].join("\n"),
  );
  await page.getByTestId("engagers-post-url").fill("https://social.example/posts/forecasting");
  await page.getByTestId("engagers-submit").click();
  const result = page.getByTestId("engagers-result");
  await expect(result).toContainText("1 added, 0 already in the feed, 1 skipped (of 2 rows)");
  await expect(result).toContainText("row 3: no company");
  await page.getByTestId("feed-kind").filter({ hasText: "Engaged" }).click();
  const alex = page.getByTestId("feed-item").filter({ hasText: "Alex Rivera" });
  await expect(alex).toContainText("Alex Rivera commented on your post");
  await expect(alex.getByTestId("feed-person")).toContainText("Head of Operations");
  await page.screenshot({ path: `${SHOTS}/signals-engagers-desktop.png`, fullPage: true });

  // Automate it: a webhook link, shown once.
  const hook = page.getByTestId("engager-webhook");
  await expect(hook.getByTestId("webhook-state")).toHaveText("Off");
  await hook.getByTestId("webhook-create").click();
  await expect(hook.getByTestId("webhook-url")).toContainText("/hooks/engagers/");
  await expect(hook.getByTestId("webhook-state")).toContainText("On (link ends …");
  await expect(hook.getByTestId("webhook-create")).toHaveText("Replace link");
  await hook.scrollIntoViewIfNeeded();
  await page.getByTestId("engagers-import").screenshot({ path: `${SHOTS}/signals-engager-webhook-desktop.png` });
  await hook.getByTestId("webhook-remove").click();
  await expect(hook.getByTestId("webhook-state")).toHaveText("Off");
});

test("M51-C3: a LinkedIn message is drafted, edited, copied and marked sent by hand (mock)", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/leads/1");
  const panel = page.getByTestId("linkedin-dm");
  await panel.getByTestId("dm-draft").click();
  await expect(panel.getByTestId("dm-text")).toHaveValue(/^Hi Dana, Thanks for the comment/);
  await expect(panel.getByTestId("dm-profile")).toHaveAttribute("href", "https://social.example/in/dana-ortiz");
  await panel.getByTestId("dm-text").fill("Hi Dana, thanks for the comment. Worth a quick chat about stock-outs?");
  await expect(panel.getByTestId("dm-mark-sent")).toBeDisabled(); // save edits first
  await panel.getByTestId("dm-save").click();
  await panel.getByTestId("dm-copy").click();
  await expect(panel.getByTestId("dm-copy")).toContainText("Copied");
  await panel.scrollIntoViewIfNeeded();
  await panel.screenshot({ path: `${SHOTS}/lead-dm-desktop.png` });
  await panel.getByTestId("dm-mark-sent").click();
  await expect(panel.getByTestId("dm-sent")).toContainText("Sent by hand");
  await expect(panel.getByTestId("dm-redraft")).toHaveCount(0);

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/leads/1");
  await phonePage.getByTestId("dm-draft").click();
  await phonePage.getByTestId("linkedin-dm").scrollIntoViewIfNeeded();
  await phonePage.getByTestId("linkedin-dm").screenshot({ path: `${SHOTS}/lead-dm-phone.png` });
  await phone.close();
});

test("M55-C1/C2: the Spend page shows routing and the security screen, and a person reviews held text (mock)", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.getByTestId("sidebar").getByRole("link", { name: "Spend" }).click();
  await expect(page.getByTestId("spend-by-route")).toContainText("writes text a person sends");
  const screenCard = page.getByTestId("security-screen");
  await expect(screenCard.getByTestId("guard-summary")).toHaveText("2 waiting for you");
  const reply = screenCard.getByTestId("guard-item").filter({ hasText: "reply_classifier" });
  await expect(reply.getByTestId("guard-reasons")).toContainText("asks to ignore earlier instructions");
  await page.screenshot({ path: `${SHOTS}/spend-security-desktop.png`, fullPage: true });
  await reply.getByTestId("guard-block").click();
  await expect(screenCard.getByTestId("guard-summary")).toHaveText("1 waiting for you");
  await screenCard.getByTestId("guard-item").filter({ hasText: "noise_gate" }).getByTestId("guard-allow").click();
  await expect(screenCard.getByTestId("guard-summary")).toHaveText("Nothing waiting");

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/spend");
  await phonePage.getByTestId("security-screen").scrollIntoViewIfNeeded();
  await phonePage.getByTestId("security-screen").screenshot({ path: `${SHOTS}/spend-security-phone.png` });
  await phone.close();
});

test("Research on tap: a lead is researched only when a person presses the button, then reviewed (mock)", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/leads/2");
  const start = page.getByTestId("research-start");
  await expect(start).toContainText("Nothing runs until you press the button");
  await start.scrollIntoViewIfNeeded();
  await start.screenshot({ path: `${SHOTS}/research-on-tap-desktop.png` });
  await start.getByTestId("research-run").click();
  const panel = page.getByTestId("research-panel");
  await expect(panel).toHaveAttribute("data-status", "draft");
  await expect(page.getByTestId("research-start")).toHaveCount(0);
  await panel.getByRole("button", { name: /Approve/ }).click();
  await expect(panel).toHaveAttribute("data-status", "approved");

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/leads/2");
  await phonePage.getByTestId("research-start").scrollIntoViewIfNeeded();
  await phonePage.getByTestId("research-start").screenshot({ path: `${SHOTS}/research-on-tap-phone.png` });
  await phone.close();
});

test("M44-C1: the content assistant drafts, edits the open post and shows its steps (mock)", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/content");
  const chat = page.getByTestId("content-chat");
  await expect(chat.getByTestId("chat-suggestion")).toHaveCount(4);

  // First message starts a chat; the reply links the new draft and shows how it got there.
  await chat.getByTestId("chat-input").fill("Write a post about cutting stockouts before the holidays");
  await chat.getByTestId("chat-send").click();
  const reply = chat.getByTestId("chat-message-assistant").last();
  await expect(reply).toContainText("I drafted");
  await reply.getByTestId("agent-steps-toggle").click();
  await expect(reply.getByTestId("agent-step")).toHaveCount(1);
  await expect(reply.getByTestId("agent-step")).toContainText("Drafted a post");
  await reply.getByTestId("chat-open-post").click();
  await expect(page.getByTestId("post-title")).toHaveValue(/cutting stockouts/i);
  await expect(chat.getByTestId("chat-context")).toContainText("cutting stockouts");

  // A follow-up in the same chat edits the post that's open (multi-turn).
  await chat.getByTestId("chat-input").fill("Make this post shorter");
  await chat.getByTestId("chat-input").press("Enter");
  await expect(chat.getByTestId("chat-message-assistant")).toHaveCount(2);
  await expect(chat.getByTestId("chat-message-assistant").last()).toContainText("I updated");
  await chat.getByTestId("chat-message-assistant").last().getByTestId("agent-steps-toggle").click();
  await expect(chat.getByTestId("chat-message-assistant").last().getByTestId("agent-step")).toHaveCount(2);
  await expect(chat.getByTestId("chat-row")).toHaveCount(1);
  await page.screenshot({ path: `${SHOTS}/content-chat-desktop.png`, fullPage: true });

  // A second chat; the first is still in the list and comes back with its history.
  await chat.getByTestId("chat-new").click();
  await expect(chat.getByTestId("chat-suggestion")).toHaveCount(4);
  await chat.getByTestId("chat-suggestion").filter({ hasText: "Suggest 3 new topics" }).click();
  await expect(chat.getByTestId("chat-see-topics")).toBeVisible();
  await expect(chat.getByTestId("chat-row")).toHaveCount(2);
  await chat.getByTestId("chat-row").filter({ hasText: "cutting stockouts" }).click();
  await expect(chat.getByTestId("chat-message-user")).toHaveCount(2);
  const stockouts = chat.getByTestId("chat-list").locator("li", { hasText: "cutting stockouts" });
  await stockouts.hover();
  await stockouts.getByTestId("chat-delete").click();
  await expect(chat.getByTestId("chat-row")).toHaveCount(1);
  await expect(chat.getByTestId("chat-row")).toContainText("Suggest 3 new topics");

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/content");
  await phonePage.getByTestId("chat-suggestion").filter({ hasText: "Plan the next 4 weeks" }).click();
  await expect(phonePage.getByTestId("chat-see-plan")).toBeVisible();
  await phonePage.getByTestId("content-chat").screenshot({ path: `${SHOTS}/content-chat-phone.png` });
  await phone.close();
});

test("M24-C5: the sidebar has a Content link", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.getByTestId("sidebar").getByRole("link", { name: "Content" }).click();
  await expect(page).toHaveURL(/\/content$/);
});

test("M25-C8: publish an approved post and take it down again", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/content");
  await page.getByTestId("post-row").filter({ hasText: "demand forecasts" }).click();
  const editor = page.getByTestId("post-editor");
  await expect(editor).toHaveAttribute("data-status", "approved");
  await page.getByTestId("post-publish").click();
  await expect(editor).toHaveAttribute("data-status", "published");
  await expect(page.getByTestId("post-live-link")).toHaveAttribute("href", /harborline\.example\/blog\//);
  await page.getByTestId("post-unpublish").click();
  await expect(editor).toHaveAttribute("data-status", "approved");
  await expect(page.getByTestId("post-live-link")).toHaveCount(0);
});

test("M26-C8: accept a suggested topic and re-check an edited draft", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/content");
  await expect(page.getByTestId("topic-row")).toHaveCount(2);
  await page.getByTestId("topic-accept").first().click();
  await expect(page.getByTestId("topic-row")).toHaveCount(1);
  await page.getByTestId("suggest-topics").click();
  await expect(page.getByTestId("topic-row")).toHaveCount(2);

  await expect(page.getByTestId("post-check")).toHaveCount(1);
  await page.getByTestId("post-summary").fill("A softer summary.");
  await page.getByTestId("post-save").click();
  await expect(page.getByTestId("post-checks")).toContainText("Not checked since the last edit");
  await page.getByTestId("post-recheck").click();
  await expect(page.getByTestId("post-checks")).toContainText("found nothing to flag");
});

test("M27-C8: approve a headline, edit one, plan more and write an approved slot", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/content");
  const slots = page.getByTestId("plan-slot");
  await expect(slots).toHaveCount(2);
  const first = slots.first();
  await expect(first).toHaveAttribute("data-status", "proposed");
  await first.getByTestId("slot-approve").click();
  await expect(slots.first()).toHaveAttribute("data-status", "approved");

  // Editing an approved slot sends it back for approval.
  await slots.first().getByTestId("slot-headline").fill("A sharper headline");
  await slots.first().getByTestId("slot-save").click();
  await expect(slots.first()).toHaveAttribute("data-status", "proposed");

  await page.getByTestId("plan-propose").click();
  await expect(slots).toHaveCount(6);

  const approved = page.locator('[data-testid="plan-slot"][data-status="approved"]').first();
  await approved.getByTestId("slot-write").click();
  await expect(page.getByTestId("post-title")).toHaveValue(/didn't fail after the promotion/);
  await expect(page.locator('[data-testid="plan-slot"][data-status="written"]')).toHaveCount(1);
});

test("M28-C9: approve and post a social post, and make a new one", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/content");
  await page.getByTestId("post-row").filter({ hasText: "demand forecasts" }).click();
  const row = page.getByTestId("social-row").first();
  await expect(row).toHaveAttribute("data-status", "draft");
  await row.getByTestId("social-approve").click();
  await expect(page.getByTestId("social-row").first()).toHaveAttribute("data-status", "approved");
  await page.getByTestId("social-row").first().getByTestId("social-post").click();
  await expect(page.getByTestId("social-row").first()).toHaveAttribute("data-status", "posted");
  await expect(page.getByTestId("social-link")).toHaveCount(2);
  await page.getByTestId("social-draft").click();
  await expect(page.getByTestId("social-row")).toHaveCount(2);
  await expect(page.getByTestId("social-row").first()).toHaveAttribute("data-status", "draft");
});

test("M29-C10: approve a script, make audio and video, approve the video", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/content");
  await page.getByTestId("post-row").filter({ hasText: "demand forecasts" }).click();
  const row = page.getByTestId("media-row").first();
  await expect(row).toHaveAttribute("data-status", "draft");
  await expect(row.getByTestId("media-produce")).toHaveCount(0); // nothing paid for before approval
  await row.getByTestId("media-approve").click();
  await expect(page.getByTestId("media-row").first()).toHaveAttribute("data-status", "approved");
  await page.getByTestId("media-row").first().getByTestId("media-produce").click();
  await expect(page.getByTestId("media-row").first()).toHaveAttribute("data-status", "produced");
  await expect(page.getByTestId("media-preview")).toBeVisible();
  await page.getByTestId("media-row").first().getByTestId("media-final").click();
  await expect(page.getByTestId("media-row").first()).toHaveAttribute("data-status", "final");

  // Editing the script sends it back and clears the video.
  await page.getByTestId("media-script").fill("A shorter script.");
  await page.getByTestId("media-save").click();
  await expect(page.getByTestId("media-row").first()).toHaveAttribute("data-status", "draft");
  await expect(page.getByTestId("media-preview")).toHaveCount(0);
});

test("M30-C5: the Overview shows live numbers and never NaN", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.getByTestId("quick-actions")).toContainText("Drafts to review");
  await expect(page.getByTestId("pipeline-funnel")).not.toContainText("NaN");
  await expect(page.getByTestId("funnel-pct").first()).toHaveText("100%");
  await expect(page.getByTestId("system-line")).toHaveCount(5);
  await expect(page.getByTestId("signal-breakdown")).toBeVisible();
});

test("M30-C6: the Noise Gate adds and removes blacklist entries and shows what was filtered", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/noise-gate");
  const rows = page.getByTestId("blacklist-row");
  await expect(rows).toHaveCount(5);
  await page.getByTestId("blacklist-input").fill("Quickhire Agency");
  await page.getByTestId("blacklist-add").click();
  await expect(rows).toHaveCount(6);
  await expect(rows.first()).toContainText("Quickhire Agency");
  await rows.first().getByTestId("blacklist-remove").click();
  await expect(rows).toHaveCount(5);
  await expect(page.getByTestId("noise-log-row")).toHaveCount(7);
  await expect(page.getByTestId("config-rules")).toContainText("on behalf of our client");
});

test("M32-C1: Settings tabs edit the brand with a live preview and save it", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings");
  await page.getByTestId("tab-brand").click();
  await expect(page).toHaveURL(/#brand$/);
  await page.getByTestId("brand-app-name").fill("Harbor Growth");
  await expect(page.getByTestId("brand-preview")).toContainText("Harbor Growth");
  await expect(page.getByTestId("brand-preview").getByTestId("brand-initial")).toHaveText("H");
  await page.getByRole("radio", { name: "teal" }).click();
  await page.getByTestId("save").click();
  await expect(page.getByTestId("saved")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/settings-brand-desktop.png`, fullPage: true });

  // An empty name is caught before saving.
  await page.getByTestId("brand-app-name").fill("");
  await page.getByTestId("save").click();
  await expect(page.getByTestId("save-bar")).toContainText("Give the app a name");
});

test("M32-C2: Targeting adds a category and a job title; Scoring shows weight shares", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#targeting");
  const cards = page.getByTestId("category-card");
  await expect(cards.first()).toBeVisible();
  const before = await cards.count();
  await page.getByTestId("new-category").fill("Returns analytics");
  await page.getByTestId("new-category").press("Enter");
  await expect(cards).toHaveCount(before + 1);
  await page.getByTestId("job-titles").getByRole("textbox").fill("Returns manager");
  await page.getByTestId("job-titles").getByRole("textbox").press("Enter");
  await expect(page.getByTestId("job-titles").getByTestId("list-chip").last()).toContainText("Returns manager");
  // M64: the relevance toggle and noise-gate term lists are editable here too.
  const relevance = page.getByTestId("relevance");
  await expect(relevance.getByTestId("require-title-and-keywords")).not.toBeChecked();
  await relevance.getByTestId("require-title-and-keywords").check();
  await expect(relevance.getByTestId("require-title-and-keywords")).toBeChecked();
  await expect(page.getByTestId("staffing-agencies")).toBeVisible();
  await page.getByTestId("save").click();
  await expect(page.getByTestId("saved")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/settings-targeting-desktop.png`, fullPage: true });

  await page.getByTestId("tab-scoring").click();
  await expect(page.getByTestId("dimension-card").first()).toBeVisible();
  await expect(page.getByTestId("weight-share").first()).toHaveText(/\d+%/);
});

test("M32-C3: Compliance is shown but has no inputs", async ({ page }) => {
  await page.goto("/settings#compliance");
  const view = page.getByTestId("compliance-view");
  await expect(view.getByTestId("compliance-region").first()).toBeVisible();
  await expect(view).toContainText("Your region");
  await expect(view.locator("input, textarea, select")).toHaveCount(0);
});

test("M32-C5: the setup wizard checks each step, saves it and finishes on the dashboard", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings");
  await page.getByTestId("run-setup").click();
  await expect(page).toHaveURL(/\/setup$/);
  await expect(page.getByTestId("setup-title")).toHaveText("Your company");
  await page.screenshot({ path: `${SHOTS}/setup-desktop.png`, fullPage: true });

  await page.getByTestId("company-region").fill("Canada");
  await expect(page.getByTestId("company-region")).toHaveValue("CA");
  await page.getByTestId("company-name-input").fill("");
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-error")).toContainText("company name");
  await page.getByTestId("company-name-input").fill("Harborline Analytics");
  await page.getByTestId("setup-next").click();

  await expect(page.getByTestId("setup-title")).toHaveText("Your brand");
  await page.getByTestId("brand-app-name").fill("Harbor Growth");
  await page.getByTestId("setup-next").click();

  await expect(page.getByTestId("setup-title")).toHaveText("Who sends the emails");
  await page.getByTestId("sender-email").fill("not-an-email");
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-error")).toContainText("email");
  await page.getByTestId("sender-email").fill("maya@harborline.example");
  await page.getByTestId("setup-next").click();

  // M38: the mailbox and Claude steps show their connection cards and can be skipped.
  await expect(page.getByTestId("setup-title")).toHaveText("Connect your mailbox");
  await expect(page.getByTestId("connection-mailbox")).toBeVisible();
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-title")).toHaveText("Add your Claude key");
  await expect(page.getByTestId("connection-anthropic")).toBeVisible();
  await page.getByTestId("setup-next").click();

  await expect(page.getByTestId("setup-title")).toHaveText("Your first case study");
  await expect(page.getByTestId("setup-case-study").first()).toBeVisible();
  await page.getByTestId("setup-next").click();

  await expect(page.getByTestId("setup-title")).toHaveText("Who to look for");
  await page.getByTestId("setup-next").click();

  await expect(page.getByTestId("setup-summary")).toContainText("maya@harborline.example");
  await page.getByTestId("setup-finish").click();
  await expect(page).toHaveURL(/\/$/);

  // What the wizard saved is what Settings shows (client-side navigation keeps the mock state).
  await page.getByTestId("sidebar").getByRole("link", { name: "Settings" }).click();
  await page.getByTestId("tab-brand").click();
  await expect(page.getByTestId("brand-app-name")).toHaveValue("Harbor Growth");

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/setup");
  await expect(phonePage.getByTestId("setup-title")).toHaveText("Your company");
  await phonePage.screenshot({ path: `${SHOTS}/setup-phone.png`, fullPage: true });
  await phone.close();
});

test("M34-C1: a saved brand changes the sidebar, the tab title and the accent colour", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#brand");
  const sidebar = page.getByTestId("sidebar");
  await expect(sidebar.getByTestId("product-name")).toHaveText("Pitchwire");
  const accent = () =>
    page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--accent-rgb").trim());
  await expect.poll(accent).toBe("0 113 227");

  await page.getByTestId("brand-app-name").fill("Harbor Growth");
  await page.getByRole("radio", { name: "teal" }).click();
  await page.getByTestId("brand-logo-input").setInputFiles({
    name: "logo.png",
    mimeType: "image/png",
    // A 1x1 PNG.
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
      "base64",
    ),
  });
  await page.getByTestId("save").click();
  await expect(page.getByTestId("saved")).toBeVisible();

  await expect(sidebar.getByTestId("product-name")).toHaveText("Harbor Growth");
  await expect(sidebar.getByTestId("brand-logo")).toBeVisible();
  await expect(page).toHaveTitle("Harbor Growth");
  await expect.poll(accent).toBe("13 148 136");
  await expect(page.locator("link[data-brand-icon]")).toHaveAttribute("href", /^data:image\/png;base64,/);
  // The active nav item uses the accent.
  const active = sidebar.getByRole("link", { name: "Settings" });
  await expect(active).toHaveCSS("background-color", "rgb(13, 148, 136)");
  await page.screenshot({ path: `${SHOTS}/brand-applied-desktop.png`, fullPage: true });
});

test("M35-C1: Settings → Team lists the owner and teammates and adds one (mock)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#team");
  await expect(page.getByTestId("team-member")).toHaveCount(2);
  await page.getByTestId("team-name").fill("Ana Ruiz");
  await page.getByTestId("team-email").fill("ana@harborline.example");
  await page.getByTestId("team-password").fill("starting-password-1");
  await page.getByTestId("team-add").click();
  await expect(page.getByTestId("team-member")).toHaveCount(3);
  await page.screenshot({ path: `${SHOTS}/settings-team-desktop.png`, fullPage: true });
});

test("M37-C1: the landing page explains how to use Pitchwire and says it's open source", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/welcome");
  const landing = page.getByTestId("landing-page");
  await expect(landing.getByTestId("open-source-badge")).toContainText("Open source · MIT license");
  await expect(landing.getByTestId("benefit")).toHaveCount(6);
  await expect(landing.getByTestId("how-step")).toHaveCount(5);
  await expect(landing.getByTestId("landing-create-account")).toHaveAttribute("href", "/login?mode=signup");
  await expect(landing.getByTestId("landing-sign-in")).toHaveAttribute("href", "/login");
  await expect(landing.getByTestId("start-deploy").getByRole("link")).toHaveAttribute("href", /DEPLOY_YOUR_OWN\.md$/);
  // Every screenshot on the page loads.
  for (const img of await landing.locator("img").all()) {
    await img.scrollIntoViewIfNeeded();
    await expect.poll(() => img.evaluate((el) => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  }
  await landing.evaluate((el) => el.scrollTo(0, 0));
  await page.screenshot({ path: `${SHOTS}/landing-desktop.png` });
  const full = await landing.evaluate((el) => el.scrollHeight);
  await page.setViewportSize({ width: 1440, height: full });
  await page.screenshot({ path: `${SHOTS}/landing-full-desktop.png` });

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  await phonePage.goto("/welcome");
  await expect(phonePage.getByTestId("landing-create-account")).toBeVisible();
  await phonePage.screenshot({ path: `${SHOTS}/landing-phone.png` });
  await phone.close();
});

test("M43-C2: the Privacy Policy and Terms are public pages linked from the landing and sign-up pages", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/welcome");
  await expect(page.getByTestId("landing-privacy")).toHaveAttribute("href", "/privacy");
  await expect(page.getByTestId("landing-terms")).toHaveAttribute("href", "/terms");
  for (const [path, testId] of [["/privacy", "privacy-page"], ["/terms", "terms-page"]]) {
    await page.goto(path);
    const legal = page.getByTestId(testId);
    await expect(legal.getByTestId("legal-template-notice")).toBeVisible();
    expect(await legal.getByTestId("legal-section").count()).toBeGreaterThan(5);
    await page.screenshot({ path: `${SHOTS}/${path.slice(1)}-desktop.png` });
  }

  const phone = await browser.newContext({ ...devices["iPhone 13"], baseURL });
  const phonePage = await phone.newPage();
  for (const path of ["/privacy", "/terms"]) {
    await phonePage.goto(path);
    await phonePage.screenshot({ path: `${SHOTS}/${path.slice(1)}-phone.png` });
  }
  await phone.close();
});

test("M37-C2: the owner creates, replaces and turns off the invite link (mock)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#team");
  const panel = page.getByTestId("invite-panel");
  await panel.getByTestId("invite-create").click();
  await expect(panel.getByTestId("invite-link")).toHaveValue(/\/login\?invite=[a-z0-9]+$/);
  await page.screenshot({ path: `${SHOTS}/settings-team-desktop.png`, fullPage: true });
  await panel.getByTestId("invite-revoke").click();
  await expect(panel.getByTestId("invite-create")).toBeVisible();
});


test("M38-C1: Settings → Connections saves a key without ever showing it, and tests the mailbox", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#connections");
  const hunter = page.getByTestId("connection-hunter");
  await expect(hunter.getByTestId("connection-status")).toHaveText("Connected");
  const apollo = page.getByTestId("connection-apollo");
  await expect(apollo.getByTestId("connection-status")).toHaveText("Not set");
  await apollo.getByRole("button", { name: /Apollo/ }).click();
  await apollo.getByTestId("field-APOLLO_API_KEY").fill("apollo-demo-key-5678");
  await apollo.getByTestId("connection-save").click();
  await expect(apollo.getByTestId("connection-status")).toHaveText("Connected");
  await expect(apollo.getByTestId("field-APOLLO_API_KEY")).toHaveValue("");
  await expect(apollo.getByTestId("field-APOLLO_API_KEY")).toHaveAttribute("placeholder", "••••5678 (saved)");

  const mailbox = page.getByTestId("connection-mailbox");
  await mailbox.getByRole("button", { name: /Your mailbox/ }).click();
  await expect(mailbox.getByTestId("field-SMTP_HOST")).toHaveAttribute("placeholder", "smtppro.mail.example (saved)");
  await mailbox.getByTestId("connection-test").click();
  await expect(mailbox.getByTestId("connection-result")).toContainText("Connected");
  await page.screenshot({ path: `${SHOTS}/settings-connections-desktop.png`, fullPage: true });
});

test("M61-C4: the outreach inbox shows active conversations and a drafted reply to approve", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/outreach");
  const inbox = page.getByTestId("conversations-inbox");
  await expect(inbox.getByTestId("replies-waiting")).toContainText("2 replies");
  const rows = inbox.getByTestId("conversation-row");
  // active filter hides won + no_reply
  await expect(rows).toHaveCount(4);

  const hot = rows.filter({ has: page.getByTestId("draft-waiting") }).first();
  await hot.getByTestId("conversation-toggle").click();
  await expect(inbox.getByTestId("reply-draft")).toBeVisible();
  await expect(inbox.getByTestId("approve-reply")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/conversations-inbox-desktop.png`, fullPage: true });

  await inbox.getByTestId("filter-all").click();
  await expect(inbox.getByTestId("conversation-row")).toHaveCount(6);
});

test("M65-C3: a lead can be labelled with its correct tier and signal from the detail page", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/leads/1");
  const card = page.getByTestId("eval-label-card");
  await expect(card).toBeVisible();
  // Pre-filled from the model's current answer, so labelling is confirm-or-correct.
  await expect(card.getByTestId("eval-tier")).toHaveValue("Developing");
  await card.getByTestId("eval-signal").selectOption("DEMAND_FORECASTING");
  await card.getByTestId("eval-save").click();
  await expect(card.getByTestId("eval-labelled")).toBeVisible();
  await expect(card.getByTestId("eval-save")).toBeDisabled();
});

test("Pipeline: filter, review, and close a draft without sending", async ({ page }) => {
  await page.goto("/leads");
  await page.getByRole("button", { name: "Review drafts" }).click();
  const review = page.getByRole("dialog", { name: "Review Riverbend Foods Distribution" });
  await expect(review).toContainText("pick accuracy across three sites");
  await expect(review).toHaveCSS("margin-top", "0px");
  await page.keyboard.press("Escape");
  await expect(review).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Draft", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("searchbox").fill("no matching company");
  await page.getByRole("button", { name: /Clear search/ }).click();
  await expect(page.getByRole("link", { name: "Riverbend Foods Distribution" })).toBeVisible();
});

test("Review sheet: approve a draft, update the queue and keep sending separate", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/leads");
  await page.getByRole("button", { name: "Review drafts" }).click();
  const sheet = page.getByRole("dialog", { name: /Review Riverbend/ });
  await sheet.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(sheet).toHaveCount(0);
  await expect(page.getByText("Lead approved. No email sent.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Riverbend Foods Distribution" })).toHaveCount(0);
  await page.getByRole("button", { name: "Approved", exact: true }).click();
  await expect(page.getByRole("link", { name: "Riverbend Foods Distribution" })).toBeVisible();
});

test("Commands switch theme, navigate and isolate MCP sandbox permissions", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dark mode" }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "Open commands" }).click();
  await page.getByRole("button", { name: "MCP sandbox" }).click();
  const panel = page.getByRole("dialog");
  const read = panel.getByRole("button", { name: "Test Read pipeline totals" });
  await panel.getByText("Connect demo", { exact: true }).click();
  await expect(read).toBeDisabled();
  await panel.getByRole("checkbox", { name: "Read pipeline totals" }).check();
  await read.click();
  await expect(panel).toContainText("8 drafts");
  await panel.getByText("Disconnect demo").click();
  await expect(read).toBeDisabled();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Control+k");
  await page.getByLabel("Search commands").fill("spend");
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Share", exact: true }).click();
  await expect(page.getByTestId("spend-by-feature").getByRole("button", { name: /deck_html/ })).toContainText("%");
});

test("Review adjacent leads with arrow keys and return to the queue", async ({ page }) => {
  await page.goto("/leads");
  await page.getByRole("button", { name: /Review Riverbend/ }).click();
  const sheet = page.getByRole("dialog");
  await page.getByRole("button", { name: "Next lead" }).click();
  await expect(sheet).not.toHaveAccessibleName(/Riverbend/);
  await page.keyboard.press("ArrowLeft");
  await expect(sheet).toHaveAccessibleName(/Riverbend/);
  await page.keyboard.press("Escape");
  await expect(sheet).toHaveCount(0);
});

test("Phone appearance follows the device until manually overridden", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await page.goto("/leads");
  const root = page.locator("html");
  await expect(root).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "Light mode", exact: true }).click();
  await page.reload();
  await expect(root).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Open commands" }).click();
  await page.getByRole("button", { name: "Use device theme" }).click();
  await expect(root).toHaveAttribute("data-theme", "dark");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(root).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Dark mode", exact: true }).click();
  await page.getByRole("button", { name: "Review drafts" }).click();
  await expect(page.getByRole("dialog")).toContainText("Riverbend");
  await expect(root).toHaveAttribute("data-theme", "dark");
});
