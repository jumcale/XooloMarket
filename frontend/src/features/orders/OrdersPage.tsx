import { ClipboardList } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { useOrders } from "@/api/trade";
import { EmptyState } from "@/components/EmptyState";
import { Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { SingleItemNotice } from "@/components/SingleItemNotice";
import { Tabs } from "@/components/Tabs";
import { Button } from "@/components/ui/button";
import { OrderCard } from "@/features/orders/OrderCard";
import { useLanguage } from "@/i18n/useLanguage";

export function OrdersPage() {
  const { t } = useLanguage();
  const [params] = useSearchParams();
  const id = params.get("id");
  const tab = params.get("tab") === "selling" ? "selling" : "buying";
  const orders = useOrders(tab === "selling" ? "seller" : "buyer", id);
  return (
    <Page title={t("nav.orders")} narrow>
      {id ? (
        <SingleItemNotice to="/orders" />
      ) : (
        <Tabs
          label={t("nav.orders")}
          items={[
            {
              to: "/orders",
              label: t("orders.buying"),
              active: tab === "buying",
            },
            {
              to: "/orders?tab=selling",
              label: t("orders.selling"),
              active: tab === "selling",
            },
          ]}
        />
      )}
      <QueryView query={orders}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState
              icon={ClipboardList}
              heading="h2"
              title={t("orders.emptyTitle")}
              description={t(`orders.empty.${tab}`)}
              action={
                <Button asChild>
                  <Link to={tab === "buying" ? "/" : "/offers"}>
                    {t(tab === "buying" ? "nav.browse" : "nav.offers")}
                  </Link>
                </Button>
              }
            />
          ) : (
            <div className="space-y-4">
              {list.map((order) => (
                <OrderCard key={order.id} order={order} />
              ))}
            </div>
          )
        }
      </QueryView>
    </Page>
  );
}
