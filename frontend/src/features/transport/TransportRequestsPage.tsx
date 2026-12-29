import { ArrowRight, Truck } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api, type Schemas } from "@/api/client";
import {
  useDeliveries,
  useMyTransporterProfile,
  useOpenDeliveries,
  type Delivery,
} from "@/api/trade";
import { useAction } from "@/api/useAction";
import { ActionButtons } from "@/components/ActionButtons";
import { AmountForm } from "@/components/AmountForm";
import { ConfirmModal } from "@/components/ConfirmModal";
import { EmptyState } from "@/components/EmptyState";
import { Card, Facts, Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { SingleItemNotice } from "@/components/SingleItemNotice";
import { StatusBadge } from "@/components/StatusBadge";
import { StatusRail } from "@/components/StatusRail";
import { Timeline } from "@/components/Timeline";
import { Button } from "@/components/ui/button";
import { useDistrictName } from "@/features/listings/useDistrictName";
import { TransportTabs } from "@/features/transport/TransportTabs";
import { useLanguage } from "@/i18n/useLanguage";
import { DELIVERY_ACTIONS, deliveryRail, type DeliveryAction } from "@/lib/actions";
import { formatDate, formatMoney } from "@/lib/format";
import { SPECIES_EMOJI } from "@/lib/marketplace";

function useDeliveryAction(requestId: string, onSuccess: () => void) {
  return useAction(
    (body: Schemas["DeliveryActionIn"]) =>
      api.post("/api/v1/delivery-requests/{request_id}/actions", {
        path: { request_id: requestId },
        body,
      }),
    { success: (_, { action }) => `deliveryDone.${action}`, onSuccess },
  );
}

function Route({ from, to }: { from: string; to: string }) {
  return (
    <p className="flex flex-wrap items-center gap-x-2 font-medium">
      {from}
      <ArrowRight aria-hidden className="size-4 shrink-0" />
      {to}
    </p>
  );
}

function PhoneLine({ label, phone }: { label: string; phone: string }) {
  return (
    <p>
      {label}:{" "}
      <a
        href={`tel:+${phone}`}
        className="inline-flex min-h-11 items-center font-medium text-primary underline underline-offset-4"
      >
        +{phone}
      </a>
    </p>
  );
}

export function DeliveryCard({ delivery }: { delivery: Delivery }) {
  const { t, lang } = useLanguage();
  const districtName = useDistrictName();
  const [asking, setAsking] = useState<DeliveryAction | null>(null);
  const close = () => {
    setAsking(null);
  };
  const act = useDeliveryAction(delivery.id, close);
  const quote = delivery.quote_price && formatMoney(delivery.quote_price, delivery.currency, lang);
  const contact = delivery.pickup_contact;
  return (
    <Card aria-label={delivery.listing_title} className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold break-words">
            <span aria-hidden>{SPECIES_EMOJI[delivery.species]} </span>
            {delivery.listing_title}
          </p>
          <p className="text-sm text-muted-foreground">
            {t("orders.number", { number: delivery.order_number })}
            {", "}
            {t(`role.${delivery.my_role}`)}
          </p>
        </div>
        <StatusBadge status={delivery.status} label={t(`deliveryStatus.${delivery.status}`)} />
      </div>
      <Route
        from={`${districtName(delivery.pickup_area)}, ${t(`region.${delivery.pickup_region}`)}`}
        to={delivery.destination}
      />
      <StatusRail
        label={t("transport.track")}
        steps={deliveryRail(delivery)}
        name={(status) => t(`deliveryStatus.${status}`)}
      />
      <Facts
        items={[
          [t("listing.quantity"), t("common.animals", { count: delivery.quantity })],
          [t("role.transporter"), delivery.transporter?.business_name ?? t("transport.openToAll")],
          [t("transport.quote"), quote ?? t("transport.noQuote")],
          [
            t("transport.date"),
            delivery.preferred_date
              ? formatDate(delivery.preferred_date, lang)
              : t("common.unknown"),
          ],
        ]}
      />
      {delivery.special_requirements && (
        <p className="selectable rounded-xl bg-muted px-3 py-2 break-words">
          {delivery.special_requirements}
        </p>
      )}
      {contact && (
        <section className="rounded-xl border border-dashed border-input bg-muted p-3 text-sm">
          <h3 className="font-medium">{t("transport.pickupContact")}</h3>
          <PhoneLine label={t("transport.sellerPhone")} phone={contact.seller_phone} />
          {contact.buyer_phone && (
            <PhoneLine label={t("transport.buyerPhone")} phone={contact.buyer_phone} />
          )}
          {contact.exact_location && <p className="selectable">{contact.exact_location}</p>}
          <p className="mt-2 text-muted-foreground">{t("transport.contactNote")}</p>
        </section>
      )}
      {asking === "quote" ? (
        <AmountForm
          id={`quote-${delivery.id}`}
          label={t("transport.quotePrice", { currency: delivery.currency })}
          submitLabel={t("deliveryAction.quote")}
          busy={act.isPending}
          onCancel={close}
          onSubmit={(quote_price) => {
            act.mutate({ action: "quote", quote_price });
          }}
        />
      ) : (
        <ActionButtons
          table={DELIVERY_ACTIONS}
          allowed={delivery.allowed_actions}
          label={(action) => t(`deliveryAction.${action}`)}
          busy={act.isPending}
          onAction={(action) => {
            if (DELIVERY_ACTIONS[action].ask) setAsking(action);
            else act.mutate({ action });
          }}
        />
      )}
      <Timeline
        items={delivery.events.map((event) => ({
          label: t(`deliveryStatus.${event.to_status}`),
          detail: event.note,
          at: event.created_at,
        }))}
      />
      {(asking === "accept_quote" ||
        asking === "schedule_pickup" ||
        asking === "confirm" ||
        asking === "cancel") && (
        <ConfirmModal
          open
          title={t(`deliveryAction.${asking}`)}
          body={t(`deliveryAsk.${asking}`, {
            amount: quote ?? "",
            name: delivery.transporter?.business_name ?? "",
          })}
          confirmLabel={t(`deliveryAction.${asking}`)}
          destructive={asking === "cancel"}
          busy={act.isPending}
          {...(asking === "schedule_pickup" && {
            note: { label: `${t("common.note")} ${t("common.optional")}` },
          })}
          onClose={close}
          onConfirm={(note) => {
            act.mutate({ action: asking, note: note || null });
          }}
        />
      )}
    </Card>
  );
}

function OpenJob({ job }: { job: Schemas["OpenDeliveryOut"] }) {
  const { t, lang } = useLanguage();
  const districtName = useDistrictName();
  const [quoting, setQuoting] = useState(false);
  const act = useDeliveryAction(job.id, () => {
    setQuoting(false);
  });
  return (
    <Card className="space-y-3">
      <Route
        from={`${districtName(job.pickup_area)}, ${t(`region.${job.pickup_region}`)}`}
        to={job.destination}
      />
      <p className="text-sm text-muted-foreground">
        {t("procurement.wants", {
          count: job.quantity,
          species: t(`species.${job.species}`),
        })}
        {job.preferred_date && `, ${formatDate(job.preferred_date, lang)}`}
      </p>
      {job.special_requirements && <p className="break-words">{job.special_requirements}</p>}
      {quoting ? (
        <AmountForm
          id={`quote-${job.id}`}
          label={t("transport.quotePrice", { currency: job.currency })}
          submitLabel={t("deliveryAction.quote")}
          busy={act.isPending}
          onCancel={() => {
            setQuoting(false);
          }}
          onSubmit={(quote_price) => {
            act.mutate({ action: "quote", quote_price });
          }}
        />
      ) : (
        <Button
          onClick={() => {
            setQuoting(true);
          }}
        >
          {t("deliveryAction.quote")}
        </Button>
      )}
    </Card>
  );
}

function OpenJobs() {
  const { t } = useLanguage();
  const { data: profile } = useMyTransporterProfile();
  const canQuote = profile?.verified === true && profile.active;
  const jobs = useOpenDeliveries(canQuote);
  if (!canQuote) return null;
  return (
    <section aria-labelledby="open-jobs" className="mb-8">
      <h2 id="open-jobs" className="mb-3 font-semibold">
        {t("transport.openJobs")}
      </h2>
      <QueryView query={jobs}>
        {(list) =>
          list.length === 0 ? (
            <p className="text-muted-foreground">{t("transport.noOpenJobs")}</p>
          ) : (
            <div className="space-y-4">
              {list.map((job) => (
                <OpenJob key={job.id} job={job} />
              ))}
            </div>
          )
        }
      </QueryView>
    </section>
  );
}

export function TransportRequestsPage() {
  const { t } = useLanguage();
  const [params] = useSearchParams();
  const id = params.get("id");
  const orderId = params.get("order");
  const deliveries = useDeliveries(id);
  const single = id !== null || orderId !== null;
  return (
    <Page title={t("nav.myTransport")} narrow>
      <TransportTabs />
      {single ? <SingleItemNotice to="/transport/requests" /> : <OpenJobs />}
      {!single && <h2 className="mb-3 font-semibold">{t("transport.requests")}</h2>}
      <QueryView query={deliveries}>
        {(all) => {
          const list = orderId ? all.filter((d) => d.order_id === orderId) : all;
          return list.length === 0 ? (
            <EmptyState
              icon={Truck}
              heading="h2"
              title={t("transport.emptyRequests.title")}
              description={t("transport.emptyRequests.body")}
              action={
                <Button asChild>
                  <Link to="/orders">{t("nav.orders")}</Link>
                </Button>
              }
            />
          ) : (
            <div className="space-y-4">
              {list.map((delivery) => (
                <DeliveryCard key={delivery.id} delivery={delivery} />
              ))}
            </div>
          );
        }}
      </QueryView>
    </Page>
  );
}
