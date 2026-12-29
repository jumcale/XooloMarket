import type { Schemas } from "@/api/client";

export type OfferAction = Schemas["OfferActionIn"]["action"];
export type OrderAction = Schemas["OrderActionIn"]["action"];
export type DeliveryAction = Schemas["DeliveryActionIn"]["action"];
export type ListingAction = Schemas["ListingStatusIn"]["action"];
export type OrderStatus = Schemas["OrderStatus"];
export type DeliveryStatus = Schemas["DeliveryStatus"];

interface ActionUi {
  variant: "default" | "outline" | "destructive";
  /** What to ask before sending it. Without this the action is sent on tap. */
  ask?: "confirm" | "note" | "required-note" | "amount" | "payment" | "review";
}

/*
 * One presentation table per state machine. They only say how an action looks: which ones a user
 * may take comes from `allowed_actions` in the API (CLAUDE.md rule 1). `Record` makes the compiler
 * reject a table that misses an action the API adds.
 */
export const OFFER_ACTIONS: Record<OfferAction, ActionUi> = {
  accept: { variant: "default", ask: "confirm" },
  counter: { variant: "outline", ask: "amount" },
  reject: { variant: "outline", ask: "confirm" },
  withdraw_counter: { variant: "outline" },
  withdraw: { variant: "outline" },
};

export const ORDER_ACTIONS: Record<OrderAction, ActionUi> = {
  pay_demo: { variant: "default", ask: "payment" },
  mark_collected: { variant: "default" },
  mark_in_transit: { variant: "default" },
  mark_delivered: { variant: "default" },
  confirm_receipt: { variant: "default", ask: "confirm" },
  complete_with_review: { variant: "default", ask: "review" },
  cancel: { variant: "outline", ask: "note" },
  dispute: { variant: "outline", ask: "required-note" },
};

export const DELIVERY_ACTIONS: Record<DeliveryAction, ActionUi> = {
  quote: { variant: "default", ask: "amount" },
  accept_quote: { variant: "default", ask: "confirm" },
  schedule_pickup: { variant: "default", ask: "note" },
  mark_picked_up: { variant: "default" },
  mark_in_transit: { variant: "default" },
  mark_delivered: { variant: "default" },
  confirm: { variant: "default", ask: "confirm" },
  cancel: { variant: "outline", ask: "confirm" },
};

export const LISTING_ACTIONS: Record<ListingAction, ActionUi> = {
  publish: { variant: "default" },
  relist: { variant: "default" },
  unpublish: { variant: "outline", ask: "confirm" },
  mark_sold: { variant: "outline", ask: "confirm" },
  expire: { variant: "outline", ask: "confirm" },
};

/** The allowed actions, in the table's order (the main one first). */
export function sortActions<A extends string>(
  table: Record<A, ActionUi>,
  allowed: readonly A[],
): A[] {
  return (Object.keys(table) as A[]).filter((action) => allowed.includes(action));
}

// --- progress rails -----------------------------------------------------------------------------

const ORDER_PATH = [
  "created",
  "payment_initiated",
  "payment_confirmed",
  "transport_requested",
  "collected",
  "in_transit",
  "delivered",
  "received",
  "completed",
] as const satisfies OrderStatus[];

const DELIVERY_PATH = [
  "requested",
  "quoted",
  "accepted",
  "pickup_scheduled",
  "picked_up",
  "in_transit",
  "delivered",
  "confirmed",
] as const satisfies DeliveryStatus[];

export interface RailStep<S extends string> {
  status: S;
  state: "done" | "current" | "todo";
}

function rail<S extends string>(path: readonly S[], reached: string): RailStep<S>[] {
  const at = path.findIndex((s) => s === reached);
  return path.map((status, i) => ({
    status,
    state: i < at || (i === at && i === path.length - 1) ? "done" : i === at ? "current" : "todo",
  }));
}

/** Where a cancelled or disputed one had got to: the last ordinary status in its history. */
function lastOnPath(
  path: readonly string[],
  status: string,
  events: { to_status: string; created_at: string }[],
): string {
  if (path.includes(status)) return status;
  const history = [...events].sort((a, b) => b.created_at.localeCompare(a.created_at)); // newest first
  return history.find((e) => path.includes(e.to_status))?.to_status ?? path[0] ?? status;
}

export function orderRail(
  order: Pick<Schemas["OrderOut"], "status" | "events" | "has_active_delivery">,
): RailStep<(typeof ORDER_PATH)[number]>[] {
  const reached = lastOnPath(ORDER_PATH, order.status, order.events);
  // Transport is optional, so its dot only shows once it's part of this order.
  const usedTransport =
    order.has_active_delivery ||
    order.status === "transport_requested" ||
    (order.events.some((e) => e.to_status === "transport_requested") &&
      ORDER_PATH.findIndex((s) => s === reached) > ORDER_PATH.indexOf("transport_requested"));
  return rail(
    ORDER_PATH.filter((s) => s !== "transport_requested" || usedTransport),
    reached,
  );
}

export function deliveryRail(delivery: Pick<Schemas["DeliveryOut"], "status" | "events">) {
  return rail(DELIVERY_PATH, lastOnPath(DELIVERY_PATH, delivery.status, delivery.events));
}

/** Mirrors the server's rule for showing the link; the server still decides. */
export function canRequestTransport(order: Schemas["OrderOut"], userId: string | undefined) {
  return (
    order.buyer.id === userId && order.status === "payment_confirmed" && !order.has_active_delivery
  );
}
