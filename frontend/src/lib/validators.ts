import { z } from "zod";

import type { TranslationKey } from "@/i18n/useLanguage";

/** Form fields hold strings; messages are translation keys (see i18n/useFieldError). */
export const key = (k: TranslationKey) => k;

export const required = (max: number, min = 1) =>
  z
    .string()
    .trim()
    .min(1, key("form.required"))
    .min(min, key("form.tooShort"))
    .max(max, key("form.tooLong"));

export const optionalText = (max: number) => z.string().trim().max(max, key("form.tooLong"));

const isMoney = (v: string) =>
  /^\d{1,10}(\.\d{1,2})?$/.test(v) && Number(v) > 0 && Number(v) <= 1_000_000_000;
export const money = z.string().trim().refine(isMoney, key("form.money"));
export const optionalMoney = z
  .string()
  .trim()
  .refine((v) => v === "" || isMoney(v), key("form.money"));

/** A number with at most one decimal in (0, max], or empty. */
export const optionalNumber = (max: number, allowZero = false) =>
  z
    .string()
    .trim()
    .refine(
      (v) =>
        v === "" || (/^\d+(\.\d)?$/.test(v) && Number(v) <= max && (allowZero || Number(v) > 0)),
      key("form.number"),
    );

export const wholeNumber = (max: number, message: TranslationKey = "form.number") =>
  z
    .string()
    .trim()
    .refine((v) => /^\d+$/.test(v) && Number(v) >= 1 && Number(v) <= max, key(message));

export const isPhone = (v: string) => {
  // Same rule as the server (lib/phone.py), which adds 252 to a local number.
  const digits = v.replace(/[\s\-()+]/g, "").replace(/^00/, "");
  return /^(0?6\d{8}|[1-9]\d{7,14})$/.test(digits);
};
export const phone = z.string().trim().refine(isPhone, key("form.phone"));

/** "" -> null, for optional API fields. */
export const orNull = (v: string): string | null => v.trim() || null;
