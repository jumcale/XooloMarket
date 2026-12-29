import { Truck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api, type Schemas } from "@/api/client";
import type { Order } from "@/api/trade";
import { useAction } from "@/api/useAction";
import { ActionButtons } from "@/components/ActionButtons";
import { ConfirmModal } from "@/components/ConfirmModal";
import { ListingLine } from "@/components/ListingLine";
import { Card } from "@/components/Page";
import { StatusBadge } from "@/components/StatusBadge";
import { StatusRail } from "@/components/StatusRail";
import { Timeline } from "@/components/Timeline";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/authContext";
import { ContactModal } from "@/features/listings/ContactModal";
import { PayModal } from "@/features/orders/PayModal";
import { ReviewModal } from "@/features/orders/ReviewModal";
import { useLanguage } from "@/i18n/useLanguage";
import { canRequestTransport, ORDER_ACTIONS, orderRail, type OrderAction } from "@/lib/actions";
import { formatMoney } from "@/lib/format";

/** SPEC §8: the simulated payment visibly "processes" for a moment. */
const DEMO_PAYMENT_MS = 1500;

export function OrderCard({ order }: { order: Order }) {
  const { t, lang } = useLanguage();
  const user = useCurrentUser();
  const [asking, setAsking] = useState<OrderAction | "contact" | null>(null);
  const close = () => {
    setAsking(null);
  };
  const act = useAction(
    async (body: Schemas["OrderActionIn"]) => {
      if (body.action === "pay_demo") await new Promise((r) => setTimeout(r, DEMO_PAYMENT_MS));
      return api.post("/api/v1/orders/{order_id}/actions", {
        path: { order_id: order.id },
        body,
      });
    },
    { success: (_, { action }) => `orderDone.${action}`, onSuccess: close },
  );
  const cash = (amount: string) => formatMoney(amount, order.currency, lang);
  const buying = order.buyer.id === user?.id;
  const selling = order.seller.id === user?.id;
  const rail = orderRail(order);

  return (
    <Card aria-label={t("orders.number", { number: order.order_number })} className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <ListingLine listing={order.listing}>
          <p>{t("orders.number", { number: order.order_number })}</p>
          <p>
            {selling
              ? t("offers.from", { name: order.buyer.full_name })
              : t("offers.to", { name: order.seller.full_name })}
          </p>
          {!buying && !selling && <p>{t("offers.from", { name: order.buyer.full_name })}</p>}
        </ListingLine>
        <StatusBadge status={order.status} label={t(`orderStatus.${order.status}`)} />
      </div>
      <StatusRail
        label={t("orders.progress")}
        steps={rail}
        name={(status) => t(`orderStatus.${status}`)}
      />
      <dl className="space-y-1 text-sm">
        <div className="flex justify-between gap-3 text-base">
          <dt>
            {t("orders.total")} ({t("offers.for", { count: order.quantity })})
          </dt>
          <dd className="font-bold">{cash(order.amount)}</dd>
        </div>
        {!buying && (
          <>
            <div className="flex justify-between gap-3 text-muted-foreground">
              <dt>{t("orders.commission")}</dt>
              <dd>{cash(order.commission_amount)}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt>{t(selling ? "orders.payout" : "orders.sellerPayout")}</dt>
              <dd className="font-medium">{cash(order.seller_payout)}</dd>
            </div>
          </>
        )}
      </dl>
      <p className="text-sm text-muted-foreground">{t("orders.demo")}</p>
      {order.has_active_delivery && (
        <p className="flex gap-2 rounded-xl bg-muted px-3 py-2 text-sm">
          <Truck aria-hidden className="mt-0.5 size-4 shrink-0" />
          {t("orders.transportActive")}
        </p>
      )}
      {canRequestTransport(order, user?.id) && (
        <Button asChild variant={order.delivery_required ? "default" : "outline"}>
          <Link to={`/transport?order=${order.id}`}>
            <Truck aria-hidden />
            {t("orders.requestTransport")}
          </Link>
        </Button>
      )}
      <ActionButtons
        table={ORDER_ACTIONS}
        allowed={order.allowed_actions}
        label={(action) => t(`orderAction.${action}`)}
        busy={act.isPending}
        onAction={(action) => {
          if (ORDER_ACTIONS[action].ask) setAsking(action);
          else act.mutate({ action });
        }}
      />
      <div className="flex flex-wrap gap-2 empty:hidden">
        {order.has_active_delivery && (buying || selling) && (
          <Button asChild variant="outline">
            <Link to={`/transport/requests?order=${order.id}`}>{t("orders.followTransport")}</Link>
          </Button>
        )}
        {buying && (
          <Button
            variant="outline"
            onClick={() => {
              setAsking("contact");
            }}
          >
            {t("orders.contactSeller")}
          </Button>
        )}
      </div>
      <Timeline
        items={order.events.map((event) => ({
          label: t(`orderStatus.${event.to_status}`),
          detail: event.note,
          at: event.created_at,
        }))}
      />

      {asking === "contact" && <ContactModal listingId={order.listing.id} onClose={close} />}
      {asking === "pay_demo" && (
        <PayModal
          amount={cash(order.amount)}
          processing={act.isPending}
          onClose={close}
          onPay={() => {
            act.mutate({ action: "pay_demo" });
          }}
        />
      )}
      {asking === "complete_with_review" && (
        <ReviewModal
          hadTransport={rail.some((s) => s.status === "transport_requested")}
          busy={act.isPending}
          onClose={close}
          onSubmit={(review) => {
            act.mutate({ action: "complete_with_review", review });
          }}
        />
      )}
      {(asking === "cancel" || asking === "dispute" || asking === "confirm_receipt") && (
        <ConfirmModal
          open
          title={t(`orderAction.${asking}`)}
          body={t(`orderAsk.${asking}`)}
          confirmLabel={t(`orderAction.${asking}`)}
          destructive={asking !== "confirm_receipt"}
          busy={act.isPending}
          {...(asking === "dispute" && {
            note: { label: t("dispute.note"), required: true },
          })}
          {...(asking === "cancel" && {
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
