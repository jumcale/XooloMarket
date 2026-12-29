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
