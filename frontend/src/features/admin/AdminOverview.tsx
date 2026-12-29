import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { api, type Schemas } from "@/api/client";
import { Card } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { useLanguage } from "@/i18n/useLanguage";
import { formatMoney } from "@/lib/format";

export function AdminOverview() {
  const { t, lang } = useLanguage();
  const overview = useQuery({
    queryKey: ["admin", "overview"],
    queryFn: ({ signal }) => api.get("/api/v1/admin/overview", { signal }),
  });
  const cash = (totals: Record<string, string>) =>
    Object.entries(totals)
      .map(([currency, amount]) => formatMoney(amount, currency, lang))
      .join(" + ") || t("dash.noRevenue");
  return (
    <QueryView query={overview}>
      {(data) => {
        const tiles: [string, string | number, string][] = [
          [t("admin.openReports"), data.open_reports, "reports"],
          [t("admin.disputed"), data.orders_by_status.disputed ?? 0, "orders&status=disputed"],
          [t("admin.pendingTransporters"), data.transporters_pending_verification, "transporters"],
          [t("admin.activeUsers"), data.active_users, "users"],
        ];
        return (
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {tiles.map(([label, value, tab]) => (
                <Link
                  key={label}
                  to={`/admin?tab=${tab}`}
                  className="rounded-2xl border bg-card p-4 hover:bg-accent"
                >
                  <span className="block text-sm text-muted-foreground">{label}</span>
                  <span className="text-2xl font-bold">{value}</span>
                </Link>
              ))}
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              <Card>
                <p className="text-sm text-muted-foreground">{t("admin.gmv")}</p>
                <p className="text-xl font-bold">{cash(data.gmv)}</p>
              </Card>
              <Card>
                <p className="text-sm text-muted-foreground">{t("admin.commission")}</p>
                <p className="text-xl font-bold">{cash(data.commission)}</p>
              </Card>
              <Card aria-labelledby="by-listing">
                <h2 id="by-listing" className="mb-2 font-semibold">
                  {t("admin.listings")}
                </h2>
                <dl className="space-y-1">
                  {Object.entries(data.listings_by_status).map(([status, count]) => (
                    <div key={status} className="flex justify-between">
                      <dt>{t(`listingStatus.${status as Schemas["ListingStatus"]}`)}</dt>
                      <dd className="font-medium">{count}</dd>
                    </div>
                  ))}
                </dl>
              </Card>
              <Card aria-labelledby="by-order">
                <h2 id="by-order" className="mb-2 font-semibold">
                  {t("admin.orders")}
                </h2>
                <dl className="space-y-1">
                  {Object.entries(data.orders_by_status).map(([status, count]) => (
                    <div key={status} className="flex justify-between">
                      <dt>{t(`orderStatus.${status as Schemas["OrderStatus"]}`)}</dt>
                      <dd className="font-medium">{count}</dd>
                    </div>
                  ))}
                </dl>
              </Card>
            </div>
          </div>
        );
      }}
    </QueryView>
  );
}
