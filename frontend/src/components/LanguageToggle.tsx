import { Languages } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useLanguage } from "@/i18n/useLanguage";

/** Shows the language you'd switch to. */
export function LanguageToggle() {
  const { isSo, toggle, t } = useLanguage();
  const code = isSo ? "EN" : "SO";
  return (
    <Button variant="ghost" size="sm" onClick={toggle} aria-label={`${code}: ${t("language.switch")}`}>
      <Languages aria-hidden />
      <span aria-hidden>{code}</span>
    </Button>
  );
}
