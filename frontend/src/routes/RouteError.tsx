import { CloudOff } from "lucide-react";
import { useEffect } from "react";
import { useRouteError } from "react-router-dom";

import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/i18n/useLanguage";

/** A page crashed, or its code couldn't be downloaded (offline, or a new version was released). */
export function RouteError() {
  const { t } = useLanguage();
  const error = useRouteError();
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <EmptyState
      icon={CloudOff}
      title={t("errorPage.title")}
      description={t("errorPage.body")}
      action={
        <Button
          onClick={() => {
            window.location.reload();
          }}
        >
          {t("errorPage.reload")}
        </Button>
      }
    />
  );
}
