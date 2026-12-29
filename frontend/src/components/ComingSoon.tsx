import { Hammer } from "lucide-react";

import { EmptyState } from "@/components/EmptyState";
import { useLanguage, type TranslationKey } from "@/i18n/useLanguage";

/** Stand-in for pages built in Prompt 7, so every route and guard already works. */
export function ComingSoon({ page }: { page: TranslationKey }) {
  const { t } = useLanguage();
  return (
    <EmptyState
      icon={Hammer}
      title={t(page)}
      description={`${t("soon.title")}. ${t("soon.body")}`}
    />
  );
}
