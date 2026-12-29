import { LoaderCircle } from "lucide-react";

import { useLanguage } from "@/i18n/useLanguage";

export function PageLoading() {
  const { t } = useLanguage();
  return (
    <div role="status" className="flex min-h-[50dvh] items-center justify-center">
      <LoaderCircle aria-hidden className="size-8 text-primary motion-safe:animate-spin" />
      <span className="sr-only">{t("common.loading")}</span>
    </div>
  );
}
