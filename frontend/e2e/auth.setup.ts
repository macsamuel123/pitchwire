import { expect, test as setup } from "@playwright/test";
import { OWNER_STATE } from "../playwright.config";

export const OWNER = { name: "Maya Okafor", email: "maya@harborline.example", password: "correct-horse-battery-1" };

setup("M35-C1: the first visitor creates the owner account and lands in the setup wizard", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByTestId("login-title")).toHaveText("Create the owner account");
  await page.screenshot({ path: "e2e/__screenshots__/login-owner-desktop.png" });
  await page.getByTestId("login-name").fill(OWNER.name);
  await page.getByTestId("login-email").fill(OWNER.email);
  await page.getByTestId("login-password").fill(OWNER.password);
  await page.getByTestId("login-submit").click();
  await expect(page).toHaveURL(/\/setup$/);
  await page.context().storageState({ path: OWNER_STATE });
});
