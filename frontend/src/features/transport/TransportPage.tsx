import { zodResolver } from "@hookform/resolvers/zod";
import { BadgeCheck, Phone, Truck } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";

import { api, type Schemas } from "@/api/client";
import { useOrder, useTransporters, type Order, type Transporter } from "@/api/trade";
import { useAction } from "@/api/useAction";
import { EmptyState } from "@/components/EmptyState";
import { Modal } from "@/components/Modal";
import { Card, Facts, Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { useCurrentUser } from "@/features/auth/authContext";
import { TransportTabs } from "@/features/transport/TransportTabs";
import { useFieldError } from "@/i18n/useFieldError";
import { useLanguage } from "@/i18n/useLanguage";
import { canRequestTransport } from "@/lib/actions";
import { businessToday, formatMoney, formatNumber } from "@/lib/format";
import { asOneOf, REGIONS } from "@/lib/marketplace";
import { key, optionalText, orNull, required } from "@/lib/validators";

export function TransporterCard({
  transporter: tp,
  onPick,
}: {
  transporter: Transporter;
  onPick?: (() => void) | undefined;
}) {
  const { t, lang } = useLanguage();
  const cash = (v: string | null) => (v ? formatMoney(v, tp.currency, lang) : t("common.unknown"));
  return (
    <Card aria-label={tp.business_name} className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold break-words">{tp.business_name}</h2>
        <p className="text-sm text-muted-foreground">
          {tp.owner_name}
          {", "}
          {t("transport.jobs", { count: tp.completed_jobs })}
          {", "}
          {tp.rating
            ? t("review.stars", { count: formatNumber(tp.rating, lang) })
            : t("transport.noRating")}
        </p>
        {tp.verified && (
          <p className="mt-1 flex items-center gap-1.5 text-sm font-medium text-primary">
            <BadgeCheck aria-hidden className="size-4 shrink-0" />
            {t("transport.checked")}
          </p>
        )}
      </div>
      <Facts
        items={[
          [t("transport.baseRate"), cash(tp.base_rate)],
          [t("transport.perKm"), cash(tp.rate_per_km)],
          [t("transport.vehicle"), tp.vehicle_info ?? t("common.unknown")],
          [t("transport.capacity"), tp.vehicle_capacity ?? t("common.unknown")],
          [t("transport.areas"), tp.service_areas.map((r) => t(`region.${r}`)).join(", ")],
        ]}
      />
      <div className="flex flex-wrap gap-2">
        {onPick && <Button onClick={onPick}>{t("transport.pick")}</Button>}
        <Button asChild variant="outline">
          <a href={`tel:+${tp.phone}`}>
            <Phone aria-hidden />+{tp.phone}
          </a>
        </Button>
      </div>
    </Card>
  );
}

const requestSchema = z.object({
  destination: required(120, 2),
  preferred_date: z.string().refine((v) => v === "" || v >= businessToday(), key("form.pastDate")),
  special_requirements: optionalText(500),
});

function RequestModal(props: {
  order: Order;
  transporter: Transporter | null;
  onClose: () => void;
}) {
  const { order, transporter, onClose } = props;
  const { t } = useLanguage();
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(requestSchema),
    defaultValues: {
      destination: "",
      preferred_date: "",
      special_requirements: "",
    },
  });
  const fieldError = useFieldError(errors);
  const send = useAction(
    (body: Schemas["DeliveryCreate"]) =>
      api.post("/api/v1/orders/{order_id}/delivery-requests", {
        path: { order_id: order.id },
        body,
      }),
    {
      success: "transport.sent",
      onSuccess: (delivery) => void navigate(`/transport/requests?id=${delivery.id}`),
    },
  );
  const submit = handleSubmit((v) => {
    send.mutate({
      destination: v.destination,
      preferred_date: orNull(v.preferred_date),
      special_requirements: orNull(v.special_requirements),
      transporter_profile_id: transporter?.id ?? null,
    });
  });
  return (
    <Modal
      open
      title={t("transport.requestTitle")}
      description={transporter?.business_name ?? t("transport.openToAll")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <form noValidate className="space-y-4" onSubmit={(event) => void submit(event)}>
        <Field
          id="destination"
          label={t("transport.destination")}
          error={fieldError("destination")}
        >
          {(control) => <Input {...control} {...register("destination")} />}
        </Field>
        <Field
          id="preferred-date"
          label={`${t("transport.date")} ${t("common.optional")}`}
          error={fieldError("preferred_date")}
        >
          {(control) => (
            <Input {...control} {...register("preferred_date")} type="date" min={businessToday()} />
          )}
        </Field>
        <Field
          id="special"
          label={`${t("transport.needs")} ${t("common.optional")}`}
          error={fieldError("special_requirements")}
        >
          {(control) => <Textarea {...control} {...register("special_requirements")} rows={2} />}
        </Field>
        <Button type="submit" size="lg" className="w-full" disabled={send.isPending}>
          {t(send.isPending ? "common.sending" : "transport.submit")}
        </Button>
      </form>
    </Modal>
  );
}

export function TransportPage() {
  const { t } = useLanguage();
  const user = useCurrentUser();
  const [params, setParams] = useSearchParams();
  const orderId = params.get("order");
  const region = asOneOf(REGIONS, params.get("region"));
  const transporters = useTransporters(region);
  const { data: order } = useOrder(user ? orderId : null);
  // undefined: closed; null: ask every transporter in the area
  const [choice, setChoice] = useState<Transporter | null>();

  const linked = params.get("request"); // notification links
  if (linked) return <Navigate replace to={`/transport/requests?id=${linked}`} />;

  const ready = order && canRequestTransport(order, user?.id);
  return (
    <Page title={t("nav.transport")} narrow>
      <TransportTabs />
      {order && (
        <Card className="mb-4 space-y-3 border-primary">
          <p className="font-medium">
            {t(ready ? "transport.chooseFor" : "transport.wrongOrder", {
              number: order.order_number,
            })}
          </p>
          {ready && (
            <Button
              variant="outline"
              onClick={() => {
                setChoice(null);
              }}
            >
              {t("transport.openToAll")}
            </Button>
          )}
        </Card>
      )}
      <div className="mb-4 max-w-xs">
        <Field id="transport-region" label={t("filter.region")}>
          {(control) => (
            <Select
              {...control}
              value={region ?? ""}
              onChange={(event) => {
                const next = new URLSearchParams(params);
                if (event.target.value) next.set("region", event.target.value);
                else next.delete("region");
                setParams(next, { replace: true });
              }}
            >
              <option value="">{t("common.any")}</option>
              {REGIONS.map((r) => (
                <option key={r} value={r}>
                  {t(`region.${r}`)}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </div>
      <QueryView query={transporters}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState
              icon={Truck}
              heading="h2"
              title={t("transport.none.title")}
              description={t("transport.none.body")}
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setParams(orderId ? { order: orderId } : {}, {
                      replace: true,
                    });
                  }}
                >
                  {t("common.clear")}
                </Button>
              }
            />
          ) : (
            <div className="space-y-4">
              {list.map((tp) => (
                <TransporterCard
                  key={tp.id}
                  transporter={tp}
                  onPick={
                    ready && tp.user_id !== user?.id
                      ? () => {
                          setChoice(tp);
                        }
                      : undefined
                  }
                />
              ))}
            </div>
          )
        }
      </QueryView>
      {ready && choice !== undefined && (
        <RequestModal
          order={order}
          transporter={choice}
          onClose={() => {
            setChoice(undefined);
          }}
        />
      )}
    </Page>
  );
}
