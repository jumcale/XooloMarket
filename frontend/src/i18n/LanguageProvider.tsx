import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { LanguageContext, translate, type Lang, type LanguageState } from "@/i18n/useLanguage";

const STORAGE_KEY = "xm-lang";

// Storage can throw (private windows, blocked site data); the app must work without it.
function readChoice(): Lang | null {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    return value === "so" || value === "en" ? value : null;
  } catch {
    return null;
  }
}

function saveChoice(lang: Lang): void {
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // Not remembered next time, but it still applies now.
  }
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, applyLang] = useState<Lang>(() => readChoice() ?? "so");

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    saveChoice(next);
    applyLang(next);
  }, []);

  const suggest = useCallback((next: Lang) => {
    if (readChoice() === null) applyLang(next);
  }, []);

  const value = useMemo<LanguageState>(
    () => ({
      lang,
      isSo: lang === "so",
      t: (key, params) => translate(lang, key, params),
      setLang,
      toggle: () => {
        setLang(lang === "so" ? "en" : "so");
      },
      suggest,
    }),
    [lang, setLang, suggest],
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}
