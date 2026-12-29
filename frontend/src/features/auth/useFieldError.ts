import type { FieldErrors, FieldValues } from "react-hook-form";

import { isTranslationKey, useLanguage } from "@/i18n/useLanguage";

/** Zod messages are translation keys; this turns a field's current one into text. */
export function useFieldError<T extends FieldValues>(errors: FieldErrors<T>) {
  const { t } = useLanguage();
  return (name: keyof T & string): string | undefined => {
    const message: unknown = errors[name]?.message;
    if (typeof message !== "string") return undefined;
    return t(isTranslationKey(message) ? message : "error.validation_error");
  };
}
