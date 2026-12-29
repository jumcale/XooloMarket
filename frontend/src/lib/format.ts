import type { Lang } from "@/i18n/useLanguage";

/** Dates are shown in Somaliland time, whatever the device is set to (PLAN D7). */
const TIME_ZONE = "Africa/Mogadishu";
const LOCALES: Record<Lang, string> = { so: "so", en: "en-GB" };

export function formatDateTime(iso: string, lang: Lang): string {
  return new Intl.DateTimeFormat(LOCALES[lang], {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: TIME_ZONE,
  }).format(new Date(iso));
}

/** For a timestamp, or a plain YYYY-MM-DD date (which has no time zone to convert). */
export function formatDate(value: string, lang: Lang): string {
  const plain = /^\d{4}-\d{2}-\d{2}$/.test(value);
  return new Intl.DateTimeFormat(LOCALES[lang], {
    dateStyle: "medium",
    timeZone: plain ? "UTC" : TIME_ZONE,
  }).format(new Date(value));
}

/** `2026-12` -> "Dec 2026". */
export function formatMonth(month: string, lang: Lang): string {
  return new Intl.DateTimeFormat(LOCALES[lang], {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${month}-01T00:00:00Z`));
}

/** Today in Somaliland as YYYY-MM-DD, for date inputs. */
export function businessToday(now = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TIME_ZONE }).format(now);
}

export function formatNumber(value: number | string, lang: Lang): string {
  return new Intl.NumberFormat(LOCALES[lang], {
    maximumFractionDigits: 2,
  }).format(Number(value));
}

/** "950 USD", "4.26 USD", "8,075,000 SLSH". The API sends exact decimal strings. */
export function formatMoney(value: string | number, currency: string, lang: Lang): string {
  const amount = Number(value);
  const digits = Number.isInteger(amount) ? 0 : 2;
  const text = new Intl.NumberFormat(LOCALES[lang], {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(amount);
  return `${text} ${currency}`;
}

/** Exact price x quantity, computed in whole cents. Only a suggestion: the server decides. */
export function multiplyMoney(price: string, quantity: number): string {
  const [whole = "0", fraction = ""] = price.split(".");
  const cents = BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0").slice(0, 2));
  const total = (cents * BigInt(quantity)).toString().padStart(3, "0");
  return `${total.slice(0, -2)}.${total.slice(-2)}`;
}
