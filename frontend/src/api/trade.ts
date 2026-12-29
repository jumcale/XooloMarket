import { useQuery } from "@tanstack/react-query";

import { api, type Schemas } from "@/api/client";

export type Offer = Schemas["OfferOut"];
export type Order = Schemas["OrderOut"];
export type Delivery = Schemas["DeliveryOut"];
export type Transporter = Schemas["TransporterOut"];
type Role = "buyer" | "seller";

/** One item when `id` is given (a notification link), otherwise the list for that role (null for
 *  both). */
export function useOffers(role: Role | null, id: string | null = null) {
  return useQuery({
    queryKey: ["offers", id ?? role ?? "all"],
    queryFn: async ({ signal }) =>
      id
        ? [
            await api.get("/api/v1/offers/{offer_id}", {
              path: { offer_id: id },
              signal,
            }),
          ]
        : api.get("/api/v1/me/offers", { query: { role }, signal }),
  });
}

export function useOrders(role: Role | null, id: string | null = null) {
  return useQuery({
    queryKey: ["orders", id ?? role ?? "all"],
    queryFn: async ({ signal }) =>
      id
        ? [
            await api.get("/api/v1/orders/{order_id}", {
              path: { order_id: id },
              signal,
            }),
          ]
        : api.get("/api/v1/me/orders", { query: { role }, signal }),
  });
}

export function useOrder(id: string | null) {
  return useQuery({
    queryKey: ["orders", "one", id],
    queryFn: ({ signal }) =>
      api.get("/api/v1/orders/{order_id}", {
        path: { order_id: id ?? "" },
        signal,
      }),
    enabled: id !== null,
  });
}

export function useDeliveries(id: string | null = null) {
  return useQuery({
    queryKey: ["deliveries", id ?? "mine"],
    queryFn: async ({ signal }) =>
      id
        ? [
            await api.get("/api/v1/delivery-requests/{request_id}", {
              path: { request_id: id },
              signal,
            }),
          ]
        : api.get("/api/v1/me/delivery-requests", { signal }),
  });
}

export function useMyTransporterProfile(enabled = true) {
  return useQuery({
    queryKey: ["transporters", "me"],
    queryFn: ({ signal }) => api.get("/api/v1/me/transporter-profile", { signal }),
    enabled,
  });
}

export function useOpenDeliveries(enabled: boolean) {
  return useQuery({
    queryKey: ["deliveries", "open"],
    queryFn: ({ signal }) => api.get("/api/v1/delivery-requests/open", { signal }),
    enabled,
  });
}

export function useTransporters(region: Schemas["Region"] | undefined) {
  return useQuery({
    queryKey: ["transporters", region ?? null],
    queryFn: ({ signal }) =>
      api.get("/api/v1/transporters", {
        query: { region: region ?? null },
        signal,
      }),
  });
}
