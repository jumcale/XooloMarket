import { Link } from "react-router-dom";

import { useLanguage } from "@/i18n/useLanguage";

/** Shown when a notification link opened one item rather than the list. */
export function SingleItemNotice({ to }: { to: string }) {
  const { t } = useLanguage();
  return (
    <Link
      to={to}
      className="mb-3 inline-flex min-h-11 items-center font-medium text-primary underline underline-offset-4"
    >
      {t("common.viewAll")}
    </Link>
  );
}
