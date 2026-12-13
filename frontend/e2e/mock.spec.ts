import { devices, expect, test } from "@playwright/test";

const PAGES = [
  { path: "/", name: "dashboard" },
  { path: "/leads", name: "leads" },
  { path: "/leads/1", name: "lead-detail" },
  { path: "/capabilities", name: "capabilities" },
  { path: "/noise-gate", name: "noise-gate" },
  { path: "/outreach", name: "outreach" },
  { path: "/settings", name: "settings" },
];

const SHOTS = "e2e/__screenshots__";

for (const { path, name } of PAGES) {
  test(`M3-C3: ${path} renders on mock data (desktop and phone)`, async ({ page, browser, baseURL }) => {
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
