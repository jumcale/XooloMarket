import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, type Schemas } from "@/api/client";
import type { Order } from "@/api/trade";
import { useAction } from "@/api/useAction";
import { Modal } from "@/components/Modal";
import { QueryView } from "@/components/QueryView";
import { Button } from "@/components/ui/button";
import { Field, Select, Textarea } from "@/components/ui/field";
import { AdminEmpty, AdminStatus } from "@/features/admin/shared";
import { useAdminFilters } from "@/features/admin/useAdminFilters";
import { OrderCard } from "@/features/orders/OrderCard";
import { useLanguage } from "@/i18n/useLanguage";
import { asOneOf } from "@/lib/marketplace";

const STATUSES: Schemas["OrderStatus"][] = [
  "disputed",
  "created",
  "payment_initiated",
  "payment_confirmed",
  "transport_requested",
  "collected",
  "in_transit",
  "delivered",
  "received",
  "completed",
  "cancelled",
];
const OUTCOMES = ["completed", "cancelled"] as const;

function ResolveModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const { t } = useLanguage();
  const [outcome, setOutcome] = useState<(typeof OUTCOMES)[number]>("cancelled");
  const [note, setNote] = useState("");
  const resolve = useAction(
    (body: Schemas["ResolveDisputeIn"]) =>
      api.post("/api/v1/admin/orders/{order_id}/resolve", {
        path: { order_id: order.id },
        body,
      }),
    { success: "admin.resolved", onSuccess: onClose },
  );
  return (
    <Modal
      open
      title={t("admin.resolve")}
      description={t("orders.number", { number: order.order_number })}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          resolve.mutate({ outcome, note: note.trim() });
        }}
      >
        <Field id="outcome" label={t("admin.outcome")}>
          {(control) => (
            <Select
              {...control}
              value={outcome}
              onChange={(event) => {
                setOutcome(asOneOf(OUTCOMES, event.target.value) ?? "cancelled");
              }}
            >
              {OUTCOMES.map((o) => (
                <option key={o} value={o}>
                  {t(`admin.outcome.${o}`)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field id="resolve-note" label={t("admin.resolveNote")}>
          {(control) => (
            <Textarea
              {...control}
              rows={3}
              maxLength={1000}
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          )}
        </Field>
        <Button
          type="submit"
          className="w-full"
          disabled={resolve.isPending || note.trim().length < 3}
        >
          {t("admin.resolve")}
        </Button>
      </form>
    </Modal>
  );
}

export function AdminOrders() {
  const { t } = useLanguage();
  const filters = useAdminFilters();
  const [resolving, setResolving] = useState<Order | null>(null);
  const query = { status: asOneOf(STATUSES, filters.status) ?? null };
  const orders = useQuery({
    queryKey: ["admin", "orders", query],
    queryFn: ({ signal }) => api.get("/api/v1/admin/orders", { query, signal }),
  });
  return (
    <>
      <div className="mb-4 max-w-xs">
        <AdminStatus filters={filters} options={STATUSES.map((s) => [s, t(`orderStatus.${s}`)])} />
      </div>
      <QueryView query={orders}>
        {(list) =>
          list.length === 0 ? (
            <AdminEmpty filters={filters} />
          ) : (
            <ul className="grid items-start gap-4 lg:grid-cols-2">
              {list.map((order) => (
                <li key={order.id} className="space-y-2">
                  <OrderCard order={order} />
                  {order.status === "disputed" && (
                    <Button
                      className="w-full"
                      onClick={() => {
                        setResolving(order);
                      }}
                    >
                      {t("admin.resolve")}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )
        }
      </QueryView>
      {resolving && (
        <ResolveModal
          order={resolving}
          onClose={() => {
            setResolving(null);
          }}
        />
      )}
    </>
  );
}
