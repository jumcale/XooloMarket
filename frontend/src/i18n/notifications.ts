import type { Schemas } from "@/api/client";
import { isTranslationKey, type Translate } from "@/i18n/useLanguage";

/** Notification `type` + `params` -> a sentence in the user's language (SPEC §8). */
export function notificationText(
  t: Translate,
  { type, params }: Pick<Schemas["NotificationOut"], "type" | "params">,
): string {
  const key = `notify.${type}`;
  return t(isTranslationKey(key) ? key : "notify.unknown", params);
}
