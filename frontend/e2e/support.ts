import AxeBuilder from "@axe-core/playwright";
import { expect, type Browser, type Page } from "@playwright/test";

import en from "../src/i18n/en.json" with { type: "json" };
import so from "../src/i18n/so.json" with { type: "json" };

export type Lang = "so" | "en";
type Key = keyof typeof en;
export type Translate = (key: Key, params?: Record<string, string | number>) => string;

/** The app's own dictionaries, so one test drives both languages and wording can change freely. */
export function translator(lang: Lang): Translate {
  const text: Record<Key, string> = lang === "so" ? so : en;
  return (key, params = {}) =>
    Object.entries(params).reduce(
      (out, [name, value]) => out.replaceAll(`{${name}}`, String(value)),
      text[key],
    );
}

export const PASSWORD = "e2e-long-password";
export const unique = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

/** A page in its own browser context: a separate person on a separate phone. */
export async function openPhone(browser: Browser, lang: Lang): Promise<Page> {
  const context = await browser.newContext({ reducedMotion: "reduce" });
  await context.addInitScript((value) => {
    localStorage.setItem("xm-lang", value);
  }, lang);
  const page = await context.newPage();
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (/Content Security Policy/i.test(message.text())) problems.push(message.text());
  });
  page.on("close", () => {
    expect(problems, "page errors and CSP violations").toEqual([]);
  });
  return page;
}

/** Real sign-up through the form. `path` is where the person wanted to go. */
export async function signUp(page: Page, t: Translate, name: string, path: string): Promise<void> {
  await page.goto(`/register?next=${encodeURIComponent(path)}`);
  await page.getByLabel(t("auth.fullName")).fill(name);
  await page.getByLabel(t("auth.email")).fill(`${name.replace(/\W/g, "")}@e2e.test`.toLowerCase());
  await page.getByLabel(t("auth.password"), { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: t("auth.register"), exact: true }).click();
  await page.waitForURL((url) => url.pathname + url.search === path);
}

/** WCAG 2.2 A and AA rules, in both themes: contrast, labels, names, roles, target size. */
export async function expectAccessible(page: Page, where: string): Promise<void> {
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await expect(page.locator("html")).toHaveClass(new RegExp(colorScheme));
    // Colors that are still fading would be measured halfway.
    await page.evaluate(() =>
      Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined))),
    );
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    const found = violations.flatMap((v) =>
      v.nodes.map((n) => `${v.id}: ${n.target.join(" ")} ${n.failureSummary ?? ""}`),
    );
    expect.soft(found, `${where}, ${colorScheme}`).toEqual([]);
  }
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect.soft(overflow, `${where} scrolls sideways`).toBe(0);
}
