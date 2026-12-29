import { ApiError } from "@/api/client";
import { isTranslationKey, type Translate } from "@/i18n/useLanguage";

/** The user's-language message for any thrown error. Never shows raw server text. */
export function errorText(t: Translate, error: unknown): string {
  const key = error instanceof ApiError ? `error.${error.code}` : "error.unknown";
  return t(isTranslationKey(key) ? key : "error.unknown");
}
