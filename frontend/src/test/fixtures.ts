import type { Schemas } from "@/api/client";
import type { ListingDetailData } from "@/api/listings";
import { json, user } from "@/test/utils";

const AT = "2026-12-20T10:00:00Z";
export const SELLER_ID = "9f1c2d3e-0000-4000-8000-000000000001";

export const card: Schemas["ListingCard"] = {
  id: "11111111-0000-4000-8000-000000000001",
  marketplace_id: "XM-000001",
  title: "Hasha Siifdaar",
  species: "camel",
  breed: "Siifdaar",
  sex: "female",
  age_years: "5.0",
  weight_kg: null,
  quantity_available: 4,
  price: "950.00",
  currency: "USD",
  price_type: "negotiable",
  region: "togdheer",
  district: "burao",
  public_location: null,
  status: "published",
  seller_type: "pastoralist",
  health_status: "healthy",
  veterinarian_verified: true,
  inspection_completed: false,
  documents_uploaded: false,
  delivery_available: true,
  featured: false,
  views_count: 12,
  thumb_url: null,
  seller: {
    id: SELLER_ID,
    full_name: "Cali Warsame",
    phone_verified: true,
    identity_verified: false,
    business_verified: false,
    rating_avg: null,
    rating_count: 0,
  },
  created_at: AT,
};

export const listing = (overrides: Partial<ListingDetailData> = {}): ListingDetailData => ({
  ...card,
  quantity: 4,
  color: null,
  purpose: "milk",
  description: "Caano badan",
  video_url: "https://video.example/camel",
  photos: [],
  price_history: [],
  is_owner: false,
  allowed_status_actions: [],
  ...overrides,
});

const ref = {
  id: card.id,
  marketplace_id: card.marketplace_id,
  title: card.title,
  species: card.species,
  thumb_url: null,
};

/** The signed-in test user is the seller. */
export const offer = (overrides: Partial<Schemas["OfferOut"]> = {}): Schemas["OfferOut"] => ({
  id: "22222222-0000-4000-8000-000000000001",
  listing: ref,
  buyer: { id: SELLER_ID, full_name: "Yuusuf Aadan" },
  seller: { id: user.id, full_name: user.full_name },
  amount: "1800.00",
  quantity: 2,
  currency: "USD",
  message: null,
  desired_date: null,
  delivery_required: false,
  status: "pending",
  counter_amount: null,
  order_id: null,
  created_at: AT,
  updated_at: null,
  events: [{ action: "create", actor_id: SELLER_ID, amount: "1800.00", created_at: AT }],
  allowed_actions: ["accept", "reject", "counter"],
  ...overrides,
});

/** The signed-in test user is the buyer. */
export const order = (overrides: Partial<Schemas["OrderOut"]> = {}): Schemas["OrderOut"] => ({
  id: "33333333-0000-4000-8000-000000000001",
  order_number: "ORD-000001",
  listing: ref,
  buyer: { id: user.id, full_name: user.full_name },
  seller: { id: SELLER_ID, full_name: "Cali Warsame" },
  quantity: 2,
  amount: "1800.00",
  currency: "USD",
  delivery_required: false,
  status: "created",
  payment_status: "pending",
  payment_method: null,
  payment_provider: null,
  commission_rate: "0.0500",
  commission_amount: "90.00",
  seller_payout: "1710.00",
  has_active_delivery: false,
  reviewed: false,
  created_at: AT,
  updated_at: null,
  events: [{ from_status: null, to_status: "created", actor_id: null, note: null, created_at: AT }],
  allowed_actions: ["pay_demo", "cancel"],
  ...overrides,
});

export const page = (items: unknown[], total = items.length) =>
  json(200, { items, page: 1, limit: 20, total });

export const BROWSE = "GET /api/v1/listings?sort=newest&page=1&limit=20";

/** What the home page asks for, all empty. */
export const emptyHome = {
  [BROWSE]: () => page([]),
  "GET /api/v1/listings/featured": () => json(200, []),
  "GET /api/v1/me/favorites": () => json(200, []),
  "GET /api/v1/market/prices?months=6": () =>
    json(200, { data_type: "asking", generated_at: AT, months: 6, region: null, rows: [] }),
};
