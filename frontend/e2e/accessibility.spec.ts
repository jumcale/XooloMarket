import { expect, test } from "@playwright/test";

import { expectAccessible, openPhone, translator, type Lang } from "./support";

/** Signed-in screens and sheets are checked inside the golden path. */
for (const lang of ["so", "en"] as const satisfies Lang[]) {
  test(`public pages are accessible in ${lang}`, async ({ browser }) => {
    const page = await openPhone(browser, lang);
    const paths = ["/", "/transport", "/market-prices", "/procurement", "/login", "/register"];
    for (const path of [...paths, "/nope"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await expectAccessible(page, path);
    }
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    await page.close();
  });
}

test("a sheet keeps the keyboard inside and gives focus back", async ({ browser }) => {
  const t = translator("en");
  const page = await openPhone(browser, "en");
  await page.goto("/");
  const opener = page.getByRole("button", { name: t("home.filters"), exact: true });
  await opener.focus();
  await page.keyboard.press("Enter");
  const sheet = page.getByRole("dialog");
  await expect(sheet).toBeVisible();
  await expectAccessible(page, "filter sheet");

  const focusables = await sheet.locator("button, input, select, a[href]").count();
  for (const key of ["Tab", "Shift+Tab"]) {
    for (let i = 0; i <= focusables + 1; i++) {
      await page.keyboard.press(key);
      expect(await sheet.evaluate((el) => el.contains(document.activeElement))).toBe(true);
    }
  }
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(opener).toBeFocused();
  await page.close();
});

test("the skip link is the first stop and leads to the content", async ({ browser }) => {
  const page = await openPhone(browser, "en");
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: translator("en")("nav.skip") });
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  await page.close();
});
