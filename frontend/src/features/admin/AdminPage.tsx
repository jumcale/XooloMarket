import { useSearchParams } from "react-router-dom";

import { Page } from "@/components/Page";
import { Tabs } from "@/components/Tabs";
import { AdminListings } from "@/features/admin/AdminListings";
import { AdminOrders } from "@/features/admin/AdminOrders";
import { AdminOverview } from "@/features/admin/AdminOverview";
import { AdminReports } from "@/features/admin/AdminReports";
import { AdminTransporters } from "@/features/admin/AdminTransporters";
import { AdminUsers } from "@/features/admin/AdminUsers";
import { useLanguage } from "@/i18n/useLanguage";
import { asOneOf } from "@/lib/marketplace";

const TABS = ["overview", "listings", "users", "orders", "reports", "transporters"] as const;
const PANELS = {
  overview: AdminOverview,
  listings: AdminListings,
  users: AdminUsers,
  orders: AdminOrders,
  reports: AdminReports,
  transporters: AdminTransporters,
};

export function AdminPage() {
  const { t } = useLanguage();
  const [params] = useSearchParams();
  const tab = asOneOf(TABS, params.get("tab")) ?? "overview";
  const Panel = PANELS[tab];
  return (
    <Page title={t("nav.admin")}>
      <Tabs
        label={t("nav.admin")}
        items={TABS.map((name) => ({
          to: name === "overview" ? "/admin" : `/admin?tab=${name}`,
          label: t(`admin.${name}`),
          active: name === tab,
        }))}
      />
      <Panel />
    </Page>
  );
}
