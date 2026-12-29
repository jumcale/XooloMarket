import { Languages } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useLanguage } from "@/i18n/useLanguage";

/** Shows the language you'd switch to. */
export function LanguageToggle() {
  const { isSo, toggle, t } = useLanguage();
  return (
    <Button variant="ghost" size="sm" onClick={toggle} aria-label={t("language.switch")}>
      <Languages aria-hidden />
      <span aria-hidden>{isSo ? "EN" : "SO"}</span>
    </Button>
  );
}
