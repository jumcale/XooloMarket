import { z } from "zod";

import type { TranslationKey } from "@/i18n/useLanguage";

// Messages are translation keys, so an error already on screen follows a language switch.
const key = (k: TranslationKey) => k;

// Mirrors backend/app/schemas/auth.py; the server has the final say.
const email = z
  .string()
  .trim()
  .min(1, key("form.required"))
  .max(254, key("form.tooLong"))
  .regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, key("form.email"));

export const loginSchema = z.object({
  email,
  password: z.string().min(1, key("form.required")).max(128, key("form.tooLong")),
});

export const registerSchema = z.object({
  full_name: z.string().trim().min(1, key("form.required")).max(120, key("form.tooLong")),
  email,
  password: z.string().min(10, key("form.passwordShort")).max(128, key("form.tooLong")),
  preferred_lang: z.enum(["so", "en"]),
});

export type LoginValues = z.infer<typeof loginSchema>;
export type RegisterValues = z.infer<typeof registerSchema>;
