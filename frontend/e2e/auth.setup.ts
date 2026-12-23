import { expect, test as setup } from "@playwright/test";
import { OWNER_STATE } from "../playwright.config";

export const OWNER = { name: "Maya Okafor", email: "maya@harborline.example", password: "correct-horse-battery-1" };

setup("M35-C1 / M36-C1: the first visitor creates the owner account and finishes the setup wizard", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  // A signed-out visitor at "/" sees the landing page (M37); Sign in leads to the owner sign-up.
  await page.goto("/");
  await expect(page.getByTestId("landing-page")).toBeVisible();
  await page.getByTestId("landing-sign-in").click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByTestId("login-title")).toHaveText("Create the owner account");
  await page.screenshot({ path: "e2e/__screenshots__/login-owner-desktop.png" });
  await page.getByTestId("login-name").fill(OWNER.name);
  await page.getByTestId("login-email").fill(OWNER.email);
  await page.getByTestId("login-password").fill(OWNER.password);
  await page.getByTestId("login-submit").click();
  await expect(page).toHaveURL(/\/setup$/);

  // M36-C1: until setup is finished, other pages lead back to the wizard, which can't be left.
  await expect(page.getByTestId("setup-title")).toHaveText("Your company");
  await expect(page.getByTestId("setup-exit")).toHaveCount(0);
  await page.goto("/leads");
  await expect(page).toHaveURL(/\/setup$/);

  // Walk the wizard on the real backend, changing the company name and brand.
  await page.getByTestId("company-name-input").fill("Northwind Advisory");
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-title")).toHaveText("Your brand");
  await page.getByTestId("brand-app-name").fill("Northwind Growth");
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-title")).toHaveText("Who sends the emails");
  await page.getByTestId("setup-next").click();
  // M38: connect the mailbox on the real backend, skip the Claude key.
  await expect(page.getByTestId("setup-title")).toHaveText("Connect your mailbox");
  const mailbox = page.getByTestId("connection-mailbox");
  await mailbox.getByTestId("field-SMTP_HOST").fill("smtp.mail.example");
  await mailbox.getByTestId("field-SMTP_PORT").fill("465");
  await mailbox.getByTestId("field-SMTP_USER").fill("maya@harborline.example");
  await mailbox.getByTestId("field-SMTP_PASSWORD").fill("app-password-1234");
  await mailbox.getByTestId("connection-save").click();
  await expect(mailbox.getByTestId("connection-status")).toHaveText("Connected");
  await expect(page.getByTestId("setup-next")).toHaveText(/^Next/);
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-title")).toHaveText("Add your Claude key");
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-title")).toHaveText("Your first case study");
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-title")).toHaveText("Who to look for");
  await page.getByTestId("setup-next").click();
  await expect(page.getByTestId("setup-summary")).toContainText("Northwind Advisory");
  await page.getByTestId("setup-finish").click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByTestId("sidebar").getByTestId("product-name")).toHaveText("Northwind Growth");

  // Put the demo company back so the other live tests see config.demo's name.
  const settings = await (await page.request.get("/api/backend/settings/")).json();
  const restore = await page.request.put("/api/backend/settings/company", {
    data: { ...settings.company, name: "Harborline Analytics" },
  });
  expect(restore.status()).toBe(200);
  await page.context().storageState({ path: OWNER_STATE });
});
