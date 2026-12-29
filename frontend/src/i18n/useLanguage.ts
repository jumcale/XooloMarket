import { createContext, useContext } from "react";

import en from "@/i18n/en.json";
import so from "@/i18n/so.json";

export type Lang = "so" | "en";
export type TranslationKey = keyof typeof en;
export type Params = Record<string, unknown>;
export type Translate = (key: TranslationKey, params?: Params) => string;

// Typed so that a key missing from the Somali dictionary is a compile error too.
export const dictionaries: Record<Lang, Record<TranslationKey, string>> = { so, en };

export function translate(lang: Lang, key: TranslationKey, params: Params = {}): string {
  return dictionaries[lang][key].replace(/\{(\w+)\}/g, (_, name: string) => {
    const value = params[name];
    return typeof value === "string" || typeof value === "number" ? String(value) : "";
  });
}

export function isTranslationKey(key: string): key is TranslationKey {
  return Object.hasOwn(en, key);
}

export interface LanguageState {
  lang: Lang;
  isSo: boolean;
  t: Translate;
  /** The user's own choice: remembered on this device. */
  setLang: (lang: Lang) => void;
  toggle: () => void;
  /** Use an account's preferred language, unless the user already chose one on this device. */
  suggest: (lang: Lang) => void;
}

export const LanguageContext = createContext<LanguageState | null>(null);

export function useLanguage(): LanguageState {
  const language = useContext(LanguageContext);
  if (!language) throw new Error("useLanguage must be used inside <LanguageProvider>");
  return language;
}
