import { devices, expect, test, type Page } from "@playwright/test";

/**
 * Every modal sits in the exact centre of the viewport, on desktop and on a phone.
 * Uses the mock UI, so it runs in the `mock` project (matched by its file name below).
 */
const MODALS: Array<{ name: string; path: string; open: (page: Page) => Promise<void> }> = [
  {
    name: "add lead",
    path: "/leads",
    open: (page) => page.getByRole("button", { name: "Add Lead" }).click(),
  },
  {
    name: "run search",
    path: "/leads",
    open: (page) => page.getByRole("button", { name: "Run Search" }).click(),
  },
  {
    name: "add capability",
    path: "/capabilities",
    open: (page) => page.getByRole("button", { name: /Add/ }).first().click(),
  },
  {
    name: "reject lead",
    path: "/leads/1",
    open: (page) => page.getByRole("button", { name: "Reject", exact: true }).first().click(),
  },
];

const VIEWPORTS = [
  { label: "desktop", options: { viewport: { width: 1440, height: 900 } } },
  { label: "laptop", options: { viewport: { width: 1280, height: 720 } } },
  { label: "phone", options: devices["iPhone 13"] },
];

for (const { label, options } of VIEWPORTS) {
  for (const modal of MODALS) {
    test(`modal "${modal.name}" is centred on ${label}`, async ({ browser, baseURL }) => {
      const context = await browser.newContext({ ...options, baseURL });
      const page = await context.newPage();
      await page.goto(modal.path);
      await modal.open(page);

      const dialog = page.getByTestId("modal");
      await expect(dialog).toBeVisible();
      // Wait for the open animation (scale 0.96 -> 1) to finish before measuring.
      await expect
        .poll(() => dialog.evaluate((el) => getComputedStyle(el).transform))
        .toMatch(/^(none|matrix\(1, 0, 0, 1, 0, 0\))$/);

      const box = (await dialog.boundingBox())!;
      const { width, height } = page.viewportSize()!;
      expect(Math.abs(box.x + box.width / 2 - width / 2)).toBeLessThanOrEqual(1);
      expect(Math.abs(box.y + box.height / 2 - height / 2)).toBeLessThanOrEqual(1);
      // Never wider or taller than the screen.
      expect(box.width).toBeLessThanOrEqual(width);
      expect(box.height).toBeLessThanOrEqual(height);

      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await context.close();
    });
  }
}

// A page wider than the phone makes the browser zoom out, which pushes fixed overlays
// (modals, the bottom bar) off-centre. Keep every route within the screen width.
const ROUTES = ["/", "/leads", "/leads/1", "/capabilities", "/noise-gate", "/outreach", "/content", "/settings", "/spend"];

for (const path of ROUTES) {
  test(`${path} has no sideways overflow on a phone`, async ({ browser, baseURL }) => {
    const context = await browser.newContext({ ...devices["iPhone 13"], baseURL });
    const page = await context.newPage();
    await page.goto(path);
    await expect(page.getByTestId("bottom-nav")).toBeVisible();
    const widths = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      screen: window.visualViewport?.width ?? window.innerWidth,
    }));
    expect(widths.scroll).toBeLessThanOrEqual(widths.screen);
    await context.close();
  });
}
