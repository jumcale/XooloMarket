import { Compass } from "lucide-react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/i18n/useLanguage";

export function NotFoundPage() {
  const { t } = useLanguage();
  return (
    <EmptyState
      icon={Compass}
      code="404"
      title={t("notFound.title")}
      description={t("notFound.body")}
      action={
        <Button asChild>
          <Link to="/">{t("common.backHome")}</Link>
        </Button>
      }
    />
  );
}
