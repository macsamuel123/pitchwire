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

const OWNER = { email: "maya@harborline.example", password: "correct-horse-battery-1" };

test("M43-C2: the Privacy Policy and Terms open without signing in", async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } });
  const page = await ctx.newPage();
  await page.goto("/privacy");
  await expect(page).toHaveURL(/\/privacy$/);
  await expect(page.getByTestId("privacy-page")).toBeVisible();
  await page.goto("/terms");
  await expect(page.getByTestId("terms-page")).toBeVisible();
  await ctx.close();
});

test("M35-C2: signed out, pages send you to sign in and the proxy refuses", async ({ browser, baseURL }) => {
  const anon = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } });
  const page = await anon.newPage();
  // M37-C1: "/" shows the landing page to signed-out visitors, at the same address.
  await page.goto("/");
  await expect(page.getByTestId("landing-page")).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/leads");
  await expect(page).toHaveURL(/\/login\?next=%2Fleads$/);
  await expect(page.getByTestId("login-title")).toHaveText("Sign in");
  expect((await anon.request.get("/api/backend/leads/")).status()).toBe(401);
  expect((await anon.request.get("/api/account/team")).status()).toBe(401);

  // Sign-up is closed after the owner.
  const signUp = await anon.request.post("/api/auth/sign-up/email", {
    data: { name: "Eve", email: "eve@elsewhere.example", password: "another-password-1" },
    headers: { origin: baseURL ?? "" },
  });
  expect(signUp.status()).toBe(403);

  await page.getByTestId("login-email").fill(OWNER.email);
  await page.getByTestId("login-password").fill("wrong-password-1");
  await page.getByTestId("login-submit").click();
  await expect(page.getByTestId("login-error")).toBeVisible();
  await page.screenshot({ path: "e2e/__screenshots__/login-desktop.png" });
  await page.getByTestId("login-password").fill(OWNER.password);
  await page.getByTestId("login-submit").click();
  await expect(page).toHaveURL(/\/leads$/);
  await expect(page.getByTestId("account-menu")).toContainText(OWNER.email);
  await anon.close();
});

test("M35-C1: the owner adds a teammate who can sign in, then removes them", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#team");
  await expect(page.getByTestId("team-member")).toHaveCount(1);
  await page.getByTestId("team-name").fill("Theo Lam");
  await page.getByTestId("team-email").fill("theo@harborline.example");
  await page.getByTestId("team-password").fill("starting-password-1");
  await page.getByTestId("team-add").click();
  await expect(page.getByTestId("team-member")).toHaveCount(2);

  const theo = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } });
  const theoPage = await theo.newPage();
  await theoPage.goto("/login");
  await theoPage.getByTestId("login-email").fill("theo@harborline.example");
  await theoPage.getByTestId("login-password").fill("starting-password-1");
  await theoPage.getByTestId("login-submit").click();
  await expect(theoPage).toHaveURL(/\/$/);
  // A teammate sees the team but can't change it.
  await theoPage.goto("/settings#team");
  await expect(theoPage.getByTestId("team-member")).toHaveCount(2);
  await expect(theoPage.getByTestId("team-add")).toHaveCount(0);

  await page.getByTestId("team-remove").click();
  await expect(page.getByTestId("team-member")).toHaveCount(1);
  expect((await theo.request.get("/api/backend/leads/")).status()).toBe(401);
  await theo.close();
});

test("M35-C2: sign out ends the session", async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } });
  const page = await ctx.newPage();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/login");
  await page.getByTestId("login-email").fill(OWNER.email);
  await page.getByTestId("login-password").fill(OWNER.password);
  await page.getByTestId("login-submit").click();
  await expect(page).toHaveURL(/\/$/);
  await page.getByTestId("sign-out").click();
  await expect(page).toHaveURL(/\/login$/);
  expect((await ctx.request.get("/api/backend/leads/")).status()).toBe(401);
  await ctx.close();
});


test("M37-C2: a new teammate creates their own account with the owner's invite link", async ({ page, browser, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#team");
  const panel = page.getByTestId("invite-panel");
  await panel.getByTestId("invite-create").click();
  const link = await panel.getByTestId("invite-link").inputValue();
  expect(link).toMatch(/\/login\?invite=[a-f0-9]+w1$/);

  // Without the link, "Create an account" asks for one.
  const visitor = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } });
  const vPage = await visitor.newPage();
  await vPage.goto("/login");
  await vPage.getByTestId("create-account").click();
  await expect(vPage.getByTestId("login-title")).toHaveText("Create an account");
  await expect(vPage.getByTestId("login-email")).toHaveCount(0);
  await vPage.getByTestId("invite-input").fill("notarealcode123");
  await vPage.getByTestId("invite-continue").click();
  await expect(vPage.getByTestId("login-error")).toContainText("isn't valid");

  // Pasting the real link opens the form, and the new account lands on the dashboard.
  await vPage.getByTestId("invite-input").fill(link);
  await vPage.getByTestId("invite-continue").click();
  await vPage.getByTestId("login-name").fill("Ana Ruiz");
  await vPage.getByTestId("login-email").fill("ana@harborline.example");
  await vPage.getByTestId("login-password").fill("ana-password-123");
  // M43-C2: the sign-up form links the Terms and Privacy Policy.
  const consent = vPage.getByTestId("signup-consent");
  await expect(consent.getByRole("link", { name: "Terms" })).toHaveAttribute("href", "/terms");
  await expect(consent.getByRole("link", { name: "Privacy Policy" })).toHaveAttribute("href", "/privacy");
  await vPage.screenshot({ path: "e2e/__screenshots__/signup-invite-desktop.png" });
  await vPage.getByTestId("login-submit").click();
  await expect(vPage).toHaveURL(/\/$/);
  await expect(vPage.getByTestId("account-menu")).toContainText("ana@harborline.example");
  await visitor.close();

  // Turning the link off stops new sign-ups with it.
  await panel.getByTestId("invite-revoke").click();
  await expect(panel.getByTestId("invite-create")).toBeVisible();
  const late = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } });
  const lPage = await late.newPage();
  await lPage.goto(link.replace(/^https?:\/\/[^/]+/, ""));
  await expect(lPage.getByTestId("invite-invalid")).toBeVisible();
  const direct = await late.request.post("/api/auth/sign-up/email", {
    data: { name: "Late", email: "late@harborline.example", password: "late-password-123" },
    headers: { origin: baseURL ?? "", "x-invite-token": link.split("invite=")[1] },
  });
  expect(direct.status()).toBe(403);
  await late.close();
});


test("M38-C2: a key saved in Settings survives a reload and is never sent back", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/settings#connections");
  const serp = page.getByTestId("connection-serpapi");
  await serp.getByRole("button", { name: /SerpApi/ }).click();
  await serp.getByTestId("field-SERPAPI_KEY").fill("live-serp-key-4321");
  await serp.getByTestId("connection-save").click();
  await expect(serp.getByTestId("connection-status")).toHaveText("Connected");
  await page.reload();
  const again = page.getByTestId("connection-serpapi");
  await again.getByRole("button", { name: /SerpApi/ }).click();
  await expect(again.getByTestId("field-SERPAPI_KEY")).toHaveAttribute("placeholder", "••••4321 (saved)");
  const raw = await page.request.get("/api/backend/connections/");
  expect(await raw.text()).not.toContain("live-serp-key-4321");

  // A bad port is refused by the server, with its reason shown.
  const mailbox = page.getByTestId("connection-mailbox");
  await mailbox.getByRole("button", { name: /Your mailbox/ }).click();
  await mailbox.getByTestId("field-SMTP_PORT").fill("99999");
  await mailbox.getByTestId("connection-save").click();
  await expect(mailbox.getByTestId("connection-error")).toContainText("port");
});

test("M44-C1: the content assistant drafts a post through the real backend", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/content");
  const chat = page.getByTestId("content-chat");
  await chat.getByTestId("chat-input").fill("Draft a post on the next topic");
  await chat.getByTestId("chat-send").click();
  const reply = chat.getByTestId("chat-message-assistant");
  await expect(reply).toContainText("Done.");
  await reply.getByTestId("agent-steps-toggle").click();
  await expect(reply.getByTestId("agent-step")).toContainText("Drafted a post");
  await reply.getByTestId("chat-open-post").click();
  await expect(page.getByTestId("post-editor")).toHaveAttribute("data-status", "draft");
  // The chat is saved: it is still there after a reload.
  await page.reload();
  await expect(page.getByTestId("chat-row")).toHaveCount(1);
});

test("M51-C3: engagers pasted into the real backend become a lead with a LinkedIn message marked sent", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/signals");
  await page.getByTestId("engagers-open").click();
  await page.getByTestId("engagers-text").fill(
    "name,headline,company,profile url,engagement\nRowan Vale,Head of Ops,Tidewater Example Logistics,https://social.example/in/rowan-vale,comment",
  );
  await page.getByTestId("engagers-submit").click();
  await expect(page.getByTestId("engagers-result")).toContainText("1 added");
  const item = page.getByTestId("feed-item").filter({ hasText: "Rowan Vale" });
  await item.getByTestId("feed-add").click();
  await page.getByTestId("feed-status").selectOption("in_pipeline");
  await page.getByTestId("feed-item").filter({ hasText: "Rowan Vale" }).getByTestId("feed-open-lead").click();
  const panel = page.getByTestId("linkedin-dm");
  await panel.getByTestId("dm-draft").click();
  await expect(panel.getByTestId("dm-text")).toHaveValue(/^Hi Rowan,/);
  await expect(panel.getByTestId("dm-profile")).toHaveAttribute("href", "https://social.example/in/rowan-vale");
  await panel.getByTestId("dm-mark-sent").click();
  await expect(panel.getByTestId("dm-sent")).toBeVisible();
});

test("M49-C4: a new signal from the real backend goes from the feed into the pipeline", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/signals");
  await page.getByTestId("feed-check").click();
  await expect(page.getByTestId("feed-check-result")).toContainText("Found");
  const item = page.getByTestId("feed-item").filter({ hasText: "Northwind Cold Chain Example" });
  await expect(item).toContainText("SEC Form D");
  await item.getByTestId("feed-add").click();
  await page.getByTestId("feed-status").selectOption("in_pipeline");
  await page.getByTestId("feed-item").filter({ hasText: "Northwind Cold Chain Example" }).getByTestId("feed-open-lead").click();
  await expect(page.getByTestId("buying-signals")).toContainText("Filed to raise $6,000,000");
});
