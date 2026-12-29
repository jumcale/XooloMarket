import { ApiError } from "@/api/client";
import { errorText } from "@/i18n/errors";
import { notificationText } from "@/i18n/notifications";
import { dictionaries, translate, type Translate, type TranslationKey } from "@/i18n/useLanguage";

const { so, en } = dictionaries;
const keys = Object.keys(en) as TranslationKey[];
const placeholders = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();
const t: Translate = (key, params) => translate("en", key, params);

describe("dictionaries", () => {
  it("have identical keys", () => {
    expect(Object.keys(so).sort()).toEqual(Object.keys(en).sort());
  });

  it("have no empty text", () => {
    expect(keys.filter((key) => !so[key].trim() || !en[key].trim())).toEqual([]);
  });

  it("use the same placeholders in both languages", () => {
    const different = keys.filter(
      (key) => placeholders(so[key]).join() !== placeholders(en[key]).join(),
    );
    expect(different).toEqual([]);
  });

  it("label payments as a demo in both languages", () => {
    for (const lang of [so, en]) {
      expect(lang["notify.order_paid"]).toContain("(Demo)");
      expect(lang["footer.demo"]).toContain("Demo");
    }
  });
});

/** Names that are the same in every language. */
const NAMES = new Set(["XooloMarket", "WhatsApp", "Soomaali", "English"]);

it("has no hardcoded text in components (CLAUDE.md rule 9)", () => {
  const files = import.meta.glob<string>(["../**/*.tsx", "!../**/*.test.tsx", "!../test/**"], {
    query: "?raw",
    import: "default",
    eager: true,
  });
  const found = Object.entries(files).flatMap(([file, source]) => {
    const jsxText = [...source.matchAll(/[^=]>\s*([A-Za-z][^<>{}();=]*?)\s*(?=<\/|\{|<[a-z])/g)];
    const attributes = [...source.matchAll(/(?:aria-label|title|placeholder|alt|label)="([^"]+)"/g)];
    return [...jsxText, ...attributes]
      .map((match) => match[1]?.trim() ?? "")
      .filter((text) => text && !NAMES.has(text))
      .map((text) => `${file}: ${text}`);
  });
  expect(Object.keys(files).length).toBeGreaterThan(40);
  expect(found).toEqual([]);
});

describe("translating server data", () => {
  it("maps error codes, and never shows raw server text", () => {
    expect(errorText(t, new ApiError(409, "duplicate_offer"))).toBe(en["error.duplicate_offer"]);
    expect(errorText(t, new ApiError(400, "brand_new_code"))).toBe(en["error.unknown"]);
    expect(errorText(t, new Error("stack trace"))).toBe(en["error.unknown"]);
  });

  it("fills notification templates from params", () => {
    const params = { listing_title: "Hasha geela", amount: "950.00", currency: "USD" };
    expect(notificationText(t, { type: "offer_received", params })).toBe(
      "New offer on Hasha geela: 950.00 USD",
    );
    expect(notificationText(t, { type: "something_new", params: {} })).toBe(en["notify.unknown"]);
  });
});
