import { useQuery } from "@tanstack/react-query";
import { HandCoins, Package, PlusCircle, Truck } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { api } from "@/api/client";
import { useFavorites } from "@/api/listings";
import { useOffers, useOrders } from "@/api/trade";
import { ListingLine } from "@/components/ListingLine";
import { Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { cardGrid, ListSkeleton } from "@/components/Skeleton";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/authContext";
import { AccountSettings } from "@/features/dashboard/AccountSettings";
import { MyListings } from "@/features/dashboard/MyListings";
import { ListingCard } from "@/features/listings/ListingCard";
import { useLanguage } from "@/i18n/useLanguage";
import { formatMoney } from "@/lib/format";

function Section({
  id,
  title,
  link,
  children,
}: {
  id: string;
  title: string;
  link?: string;
  children: ReactNode;
}) {
  const { t } = useLanguage();
  return (
    <section aria-labelledby={id} className="mt-8">
      <div className="mb-3 flex min-h-11 items-center justify-between gap-3">
        <h2 id={id} className="text-lg font-semibold">
          {title}
        </h2>
        {link && (
          <Link
            to={link}
            aria-label={`${t("common.viewAll")}: ${title}`}
            className="flex min-h-11 items-center text-sm font-medium text-primary underline underline-offset-4"
          >
            {t("common.viewAll")}
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

function Stats() {
  const { t, lang } = useLanguage();
  const stats = useQuery({
    queryKey: ["dashboard"],
    queryFn: ({ signal }) => api.get("/api/v1/me/dashboard", { signal }),
  });
  return (
    <QueryView query={stats} skeleton={<ListSkeleton rows={1} />}>
      {(data) => {
        const revenue = Object.entries(data.revenue);
        const tiles: [string, ReactNode, string][] = [
          [t("dash.activeOrders"), data.active_orders, "/orders"],
          [t("dash.offersReceived"), data.open_offers_received, "/offers"],
          [t("dash.offersSent"), data.open_offers_sent, "/offers?tab=sent"],
          [t("dash.liveListings"), data.listings_by_status.published ?? 0, "#my-listings"],
        ];
        return (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {tiles.map(([label, value, to]) => (
              <Link key={label} to={to} className="rounded-2xl border bg-card p-4 hover:bg-accent">
                <span className="block text-sm text-muted-foreground">{label}</span>
                <span className="text-2xl font-bold">{value}</span>
              </Link>
            ))}
            <div className="col-span-2 rounded-2xl border bg-card p-4 md:col-span-4">
              <p className="text-sm text-muted-foreground">{t("dash.revenue")}</p>
              <p className="text-xl font-bold">
                {revenue.length === 0
                  ? t("dash.noRevenue")
                  : revenue
                      .map(([currency, amount]) => formatMoney(amount, currency, lang))
                      .join(" + ")}
              </p>
            </div>
          </div>
        );
      }}
    </QueryView>
  );
}

function Nothing() {
  const { t } = useLanguage();
  return (
    <p className="rounded-2xl border bg-card p-4 text-muted-foreground">
      {t("dash.nothing")}{" "}
      <Link to="/" className="font-medium text-primary underline underline-offset-4">
        {t("nav.browse")}
      </Link>
    </p>
  );
}

const rowClass = "flex flex-wrap items-start justify-between gap-2 rounded-2xl border bg-card p-4";

function RecentTrade() {
  const { t, lang } = useLanguage();
  const offers = useOffers(null);
  const orders = useOrders(null);
  return (
    <div className="md:grid md:grid-cols-2 md:gap-6">
      <Section id="recent-offers" title={t("dash.recentOffers")} link="/offers">
        <QueryView query={offers}>
          {(list) =>
            list.length === 0 ? (
              <Nothing />
            ) : (
              <ul className="space-y-3">
                {list.slice(0, 3).map((offer) => (
                  <li key={offer.id} className={rowClass}>
                    <ListingLine listing={offer.listing}>
                      {formatMoney(offer.counter_amount ?? offer.amount, offer.currency, lang)}
                    </ListingLine>
                    <Link to={`/offers?id=${offer.id}`}>
                      <StatusBadge status={offer.status} label={t(`offerStatus.${offer.status}`)} />
                    </Link>
                  </li>
                ))}
              </ul>
            )
          }
        </QueryView>
      </Section>
      <Section id="recent-orders" title={t("dash.recentOrders")} link="/orders">
        <QueryView query={orders}>
          {(list) =>
            list.length === 0 ? (
              <Nothing />
            ) : (
              <ul className="space-y-3">
                {list.slice(0, 3).map((order) => (
                  <li key={order.id} className={rowClass}>
                    <ListingLine listing={order.listing}>
                      {formatMoney(order.amount, order.currency, lang)}
                    </ListingLine>
                    <Link to={`/orders?id=${order.id}`}>
                      <StatusBadge status={order.status} label={t(`orderStatus.${order.status}`)} />
                    </Link>
                  </li>
                ))}
              </ul>
            )
          }
        </QueryView>
      </Section>
    </div>
  );
}

export function DashboardPage() {
  const { t } = useLanguage();
  const user = useCurrentUser();
  const favorites = useFavorites();
  if (!user) return null; // RequireAuth guards this page
  return (
    <Page title={t("dash.hello", { name: user.full_name })}>
      <div className="mb-5 flex flex-wrap gap-2">
        <Button asChild>
          <Link to="/sell">
            <PlusCircle aria-hidden />
            {t("home.sellCta.action")}
          </Link>
        </Button>
        <Button asChild variant="outline">
          <Link to="/offers">
            <HandCoins aria-hidden />
            {t("nav.offers")}
          </Link>
        </Button>
        <Button asChild variant="outline">
          <Link to="/orders">
            <Package aria-hidden />
            {t("nav.orders")}
          </Link>
        </Button>
        <Button asChild variant="outline">
          <Link to="/transport/requests">
            <Truck aria-hidden />
            {t("nav.myTransport")}
          </Link>
        </Button>
      </div>
      <Stats />
      <Section id="my-listings" title={t("dash.myListings")}>
        <MyListings />
      </Section>
      <RecentTrade />
      <Section id="saved" title={t("dash.saved")}>
        <QueryView query={favorites}>
          {(list) =>
            list.length === 0 ? (
              <Nothing />
            ) : (
              <ul className={cardGrid}>
                {list.map((listing) => (
                  <li key={listing.id} className="flex *:w-full">
                    <ListingCard listing={listing} />
                  </li>
                ))}
              </ul>
            )
          }
        </QueryView>
      </Section>
      <Section id="settings" title={t("dash.settings")}>
        <div className="max-w-xl">
          <AccountSettings user={user} />
        </div>
      </Section>
    </Page>
  );
}
