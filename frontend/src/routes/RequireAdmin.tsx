import { ShieldAlert } from "lucide-react";
import { Link, Outlet } from "react-router-dom";

import { EmptyState } from "@/components/EmptyState";
import { PageLoading } from "@/components/PageLoading";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/authContext";
import { useLanguage } from "@/i18n/useLanguage";

/** Everyone who isn't an admin, guests included, sees the 403 page (SPEC §8, §10). */
export function RequireAdmin() {
  const { status, user } = useAuth();
  const { t } = useLanguage();
  if (status === "loading") return <PageLoading />;
  if (user?.role !== "admin") {
    return (
      <EmptyState
        icon={ShieldAlert}
        code="403"
        title={t("forbidden.title")}
        description={t("forbidden.body")}
        action={
          <Button asChild>
            <Link to="/">{t("common.backHome")}</Link>
          </Button>
        }
      />
    );
  }
  return <Outlet />;
}
