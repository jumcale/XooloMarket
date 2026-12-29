import { HandCoins } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api, type Schemas } from "@/api/client";
import { useOffers, type Offer } from "@/api/trade";
import { useAction } from "@/api/useAction";
import { ActionButtons } from "@/components/ActionButtons";
import { AmountForm } from "@/components/AmountForm";
import { ConfirmModal } from "@/components/ConfirmModal";
import { EmptyState } from "@/components/EmptyState";
import { ListingLine } from "@/components/ListingLine";
import { Card, Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { SingleItemNotice } from "@/components/SingleItemNotice";
import { StatusBadge } from "@/components/StatusBadge";
import { Tabs } from "@/components/Tabs";
import { Timeline } from "@/components/Timeline";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/authContext";
import { isTranslationKey, useLanguage } from "@/i18n/useLanguage";
import { OFFER_ACTIONS, type OfferAction } from "@/lib/actions";
import { formatDate, formatMoney } from "@/lib/format";

export function OfferCard({ offer }: { offer: Offer }) {
  const { t, lang } = useLanguage();
  const user = useCurrentUser();
  const [asking, setAsking] = useState<OfferAction | null>(null);
  const act = useAction(
    (body: Schemas["OfferActionIn"]) =>
      api.post("/api/v1/offers/{offer_id}/actions", {
        path: { offer_id: offer.id },
        body,
      }),
    {
      success: (_, { action }) => `offerDone.${action}`,
      onSuccess: () => {
        setAsking(null);
      },
    },
  );
  const cash = (amount: string) => formatMoney(amount, offer.currency, lang);
  const selling = offer.seller.id === user?.id;
  const agreed =
    offer.status === "countered" ? (offer.counter_amount ?? offer.amount) : offer.amount;

  return (
    <Card aria-label={offer.listing.title} className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <ListingLine listing={offer.listing}>
          {selling
            ? t("offers.from", { name: offer.buyer.full_name })
            : t("offers.to", { name: offer.seller.full_name })}
        </ListingLine>
        <StatusBadge status={offer.status} label={t(`offerStatus.${offer.status}`)} />
      </div>
      <div>
        <p className="text-xl font-bold">
          {cash(offer.counter_amount ?? offer.amount)}{" "}
          <span className="text-sm font-normal text-muted-foreground">
            {t("offers.for", { count: offer.quantity })}
          </span>
        </p>
        {offer.counter_amount && (
          <p className="text-sm text-muted-foreground">
            {t("offers.original")}: {cash(offer.amount)}
          </p>
        )}
        {offer.desired_date && (
          <p className="text-sm text-muted-foreground">
            {t("offers.wants", { date: formatDate(offer.desired_date, lang) })}
          </p>
        )}
        {offer.delivery_required && (
          <p className="text-sm text-muted-foreground">{t("offers.needsDelivery")}</p>
        )}
      </div>
      {offer.message && (
        <blockquote className="selectable rounded-xl bg-muted px-3 py-2 break-words">
          {offer.message}
        </blockquote>
      )}
      {asking === "counter" ? (
        <AmountForm
          id={`counter-${offer.id}`}
          label={t("offerForm.amount", { currency: offer.currency })}
          submitLabel={t("common.send")}
          busy={act.isPending}
          onSubmit={(counter_amount) => {
            act.mutate({ action: "counter", counter_amount });
          }}
          onCancel={() => {
            setAsking(null);
          }}
        />
      ) : (
        <ActionButtons
          table={OFFER_ACTIONS}
          allowed={offer.allowed_actions}
          label={(action) => t(`offerAction.${action}`)}
          busy={act.isPending}
          onAction={(action) => {
            if (OFFER_ACTIONS[action].ask) setAsking(action);
            else act.mutate({ action });
          }}
        />
      )}
      {offer.order_id && (
        <Button asChild>
          <Link to={`/orders?id=${offer.order_id}`}>{t("offers.openOrder")}</Link>
        </Button>
      )}
      <Timeline
        items={offer.events.map((event) => {
          const key = `offerEvent.${event.action}`;
          return {
            label: isTranslationKey(key) ? t(key) : event.action,
            detail: event.amount && cash(event.amount),
            at: event.created_at,
          };
        })}
      />
      {(asking === "accept" || asking === "reject") && (
        <ConfirmModal
          open
          title={t(`offerAction.${asking}`)}
          body={t(`offerAsk.${asking}`, {
            amount: cash(agreed),
            count: offer.quantity,
          })}
          confirmLabel={t(`offerAction.${asking}`)}
          destructive={asking === "reject"}
          busy={act.isPending}
          onClose={() => {
            setAsking(null);
          }}
          onConfirm={() => {
            act.mutate({ action: asking });
          }}
        />
      )}
    </Card>
  );
}

export function OffersPage() {
  const { t } = useLanguage();
  const [params] = useSearchParams();
  const id = params.get("id");
  const tab = params.get("tab") === "sent" ? "sent" : "received";
  const offers = useOffers(tab === "sent" ? "buyer" : "seller", id);
  return (
    <Page title={t("nav.offers")} narrow>
      {id ? (
        <SingleItemNotice to="/offers" />
      ) : (
        <Tabs
          label={t("nav.offers")}
          items={[
            {
              to: "/offers",
              label: t("offers.received"),
              active: tab === "received",
            },
            {
              to: "/offers?tab=sent",
              label: t("offers.sent"),
              active: tab === "sent",
            },
          ]}
        />
      )}
      <QueryView query={offers}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState
              icon={HandCoins}
              heading="h2"
              title={t("offers.emptyTitle")}
              description={t(`offers.empty.${tab}`)}
              action={
                <Button asChild>
                  <Link to={tab === "sent" ? "/" : "/sell"}>
                    {t(tab === "sent" ? "nav.browse" : "home.sellCta.action")}
                  </Link>
                </Button>
              }
            />
          ) : (
            <div className="space-y-4">
              {list.map((offer) => (
                <OfferCard key={offer.id} offer={offer} />
              ))}
            </div>
          )
        }
      </QueryView>
    </Page>
  );
}
