import openapi from "@/api/generated/openapi.json";
import type { PriceRow } from "@/api/market";
import { summarize } from "@/api/market";
import { readFilters, withFilters } from "@/features/listings/filters";
import {
  DELIVERY_ACTIONS,
  deliveryRail,
  LISTING_ACTIONS,
  OFFER_ACTIONS,
  ORDER_ACTIONS,
  orderRail,
  sortActions,
} from "@/lib/actions";
import { businessToday, formatMoney, multiplyMoney } from "@/lib/format";
import { verification } from "@/lib/marketplace";
import { isPhone } from "@/lib/validators";
import { card, order } from "@/test/fixtures";

const event = (to: string, minute: number) => ({
  from_status: null,
  to_status: to as "created",
  actor_id: null,
  note: null,
  created_at: `2026-12-20T10:${String(minute).padStart(2, "0")}:00Z`,
});

describe("action tables", () => {
  const schemas = openapi.components.schemas;
  it.each([
    ["offer", OFFER_ACTIONS, schemas.OfferActionIn.properties.action.enum],
    ["order", ORDER_ACTIONS, schemas.OrderActionIn.properties.action.enum],
    ["delivery", DELIVERY_ACTIONS, schemas.DeliveryActionIn.properties.action.enum],
    ["listing", LISTING_ACTIONS, schemas.ListingStatusIn.properties.action.enum],
  ])("cover exactly the API's %s actions", (_, table, actions) => {
    expect(Object.keys(table).sort()).toEqual([...actions].sort());
  });

  it("show only what the API allows, main action first", () => {
    expect(sortActions(ORDER_ACTIONS, ["cancel", "pay_demo"])).toEqual(["pay_demo", "cancel"]);
    expect(sortActions(ORDER_ACTIONS, [])).toEqual([]);
  });
});

describe("progress rails", () => {
  const states = (steps: { state: string }[]) => steps.map((s) => s.state[0]).join("");

  it("has 9 order steps with transport and 8 without", () => {
    expect(states(orderRail(order()))).toBe("ctttttttt".slice(0, 8));
    const moving = order({ status: "transport_requested", has_active_delivery: true });
    expect(states(orderRail(moving))).toBe("dddcttttt");
    expect(states(orderRail(order({ status: "completed" })))).toBe("dddddddd");
  });

  it("keeps the transport step after delivery, but not when transport was cancelled", () => {
    const events = [event("payment_confirmed", 1), event("transport_requested", 2)];
    const delivered = order({ status: "received", events: [...events, event("received", 9)] });
    expect(orderRail(delivered)).toHaveLength(9);
    const back = order({
      status: "payment_confirmed",
      events: [...events, event("payment_confirmed", 3)],
    });
    expect(orderRail(back)).toHaveLength(8);
  });

  it("stops a disputed or cancelled order where it had got to", () => {
    const disputed = order({
      status: "disputed",
      events: [event("disputed", 9), event("in_transit", 5), event("created", 1)],
    });
    expect(orderRail(disputed).find((s) => s.state === "current")?.status).toBe("in_transit");
    expect(
      deliveryRail({
        status: "cancelled",
        events: [event("quoted", 2), event("cancelled", 3)] as never,
      }).find((s) => s.state === "current")?.status,
    ).toBe("quoted");
  });
});

describe("money and dates", () => {
  it("multiplies exactly, without floats", () => {
    expect(multiplyMoney("0.07", 3)).toBe("0.21");
    expect(multiplyMoney("1.1", 3)).toBe("3.30");
    expect(multiplyMoney("999999999.99", 10_000)).toBe("9999999999900.00");
  });

  it("shows cents only when there are some", () => {
    expect(formatMoney("950.00", "USD", "en")).toBe("950 USD");
    expect(formatMoney("4.5", "USD", "en")).toBe("4.50 USD");
    expect(formatMoney("8075000.00", "SLSH", "en")).toBe("8,075,000 SLSH");
  });

  it("uses the Somaliland date", () => {
    expect(businessToday(new Date("2026-12-20T21:30:00Z"))).toBe("2026-12-21");
  });
});

describe("verification badge", () => {
  it.each([
    [0, "0"],
    [1, "0"],
    [2, "1"],
    [3, "1"],
    [4, "2"],
    [5, "2"],
    [6, "3"],
  ])("%i checks is tier %s", (count, tier) => {
    const on = (i: number) => i < count;
    const result = verification({
      veterinarian_verified: on(3),
      inspection_completed: on(4),
      documents_uploaded: on(5),
      seller: { phone_verified: on(0), identity_verified: on(1), business_verified: on(2) },
    });
    expect(result).toMatchObject({ count, tier });
  });
  it("counts seller and listing checks together", () => {
    expect(verification(card).count).toBe(2);
  });
});

describe("browse filters", () => {
  it("ignores anything invalid in the URL", () => {
    const read = readFilters(
      new URLSearchParams(
        "species=dragon&region=sool&district=burao&max_price=-5&page=0&sort=x&currency=EUR",
      ),
    );
    expect(read).toMatchObject({ region: "sool", page: 1, sort: "newest" });
    for (const name of ["species", "district", "max_price", "currency"] as const) {
      expect(read[name]).toBeUndefined();
    }
  });

  it("goes back to page 1 when a filter changes", () => {
    const next = withFilters(new URLSearchParams("page=3&species=goat"), { species: "sheep" });
    expect(next.toString()).toBe("species=sheep");
  });
});

it.each([
  ["063 411 2233", true],
  ["+252 63 411 2233", true],
  ["0123456789", false],
  ["12345", false],
])("phone number %s: %s", (value, ok) => {
  expect(isPhone(value)).toBe(ok);
});

it("weights market averages by the number of listings", () => {
  const row = (avg: string, count: number, region: "sool" | "awdal"): PriceRow => ({
    species: "camel",
    region,
    month: "2026-12",
    currency: "USD",
    avg_price: avg,
    min_price: avg,
    max_price: avg,
    sample_count: count,
  });
  expect(summarize([row("100", 3, "sool"), row("200", 1, "awdal")], "species")).toEqual([
    { key: "camel", average: 125, lowest: 100, highest: 200, samples: 4 },
  ]);
});
