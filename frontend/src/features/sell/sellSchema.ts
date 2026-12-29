import { z } from "zod";

import type { Schemas } from "@/api/client";
import type { ListingDetailData } from "@/api/listings";
import {
  CURRENCIES,
  HEALTH,
  PRICE_TYPES,
  PURPOSES,
  REGIONS,
  SELLER_TYPES,
  SEXES,
  SPECIES,
} from "@/lib/marketplace";
import {
  key,
  money,
  optionalNumber,
  optionalText,
  orNull,
  phone,
  required,
  wholeNumber,
} from "@/lib/validators";

const choice = { error: key("form.required") };

/** Same limits as the server's ListingCreate, which has the final say. */
export const sellSchema = z.object({
  species: z.enum(SPECIES, choice),
  seller_type: z.enum(SELLER_TYPES, choice),
  title: required(120, 3),
  breed: optionalText(80),
  sex: z.enum(SEXES, choice),
  age_years: optionalNumber(60, true),
  weight_kg: optionalNumber(2000),
  color: optionalText(80),
  purpose: z.enum(PURPOSES, choice),
  quantity: wholeNumber(10_000),
  description: optionalText(3000),
  video_url: optionalText(500).refine(
    (v) => v === "" || /^https:\/\/\S+$/.test(v),
    key("form.https"),
  ),
  region: z.enum(REGIONS, choice),
  district: z.string().min(1, key("form.district")),
  public_location: optionalText(120),
  contact_phone: phone,
  exact_location: optionalText(300),
  price: money,
  currency: z.enum(CURRENCIES, choice),
  price_type: z.enum(PRICE_TYPES, choice),
  delivery_available: z.boolean(),
  health_status: z.enum(HEALTH, choice),
});
export type SellValues = z.infer<typeof sellSchema>;

export const STEPS: { name: StepName; fields: (keyof SellValues)[] }[] = [
  { name: "type", fields: ["species", "seller_type"] },
  { name: "photos", fields: [] },
  {
    name: "info",
    fields: [
      "title",
      "breed",
      "sex",
      "age_years",
      "weight_kg",
      "color",
      "purpose",
      "quantity",
      "description",
      "video_url",
    ],
  },
  {
    name: "location",
    fields: ["region", "district", "public_location", "contact_phone", "exact_location"],
  },
  {
    name: "price",
    fields: ["price", "currency", "price_type", "delivery_available"],
  },
  { name: "health", fields: ["health_status"] },
  { name: "preview", fields: [] },
];
export type StepName = "type" | "photos" | "info" | "location" | "price" | "health" | "preview";

/** The first step that has a field with an error, to take the seller straight to it. */
export function stepOf(fields: string[]): number {
  const index = STEPS.findIndex((step) => step.fields.some((f) => fields.includes(f)));
  return Math.max(index, 0);
}

const EMPTY = {
  title: "",
  breed: "",
  age_years: "",
  weight_kg: "",
  color: "",
  quantity: "1",
  description: "",
  video_url: "",
  district: "",
  public_location: "",
  exact_location: "",
  price: "",
  currency: "USD",
  price_type: "negotiable",
  delivery_available: false,
  health_status: "unknown",
} as const;

export function newValues(accountPhone: string | null): Partial<SellValues> {
  return { ...EMPTY, contact_phone: accountPhone ?? "" };
}

export function valuesOf(listing: ListingDetailData, contact: Schemas["ContactOut"]): SellValues {
  return {
    species: listing.species,
    seller_type: listing.seller_type,
    title: listing.title,
    breed: listing.breed ?? "",
    sex: listing.sex,
    age_years: listing.age_years ?? "",
    weight_kg: listing.weight_kg ?? "",
    color: listing.color ?? "",
    purpose: listing.purpose,
    quantity: String(listing.quantity),
    description: listing.description,
    video_url: listing.video_url ?? "",
    region: listing.region,
    district: listing.district,
    public_location: listing.public_location ?? "",
    contact_phone: contact.phone,
    exact_location: contact.exact_location ?? "",
    price: listing.price,
    currency: listing.currency,
    price_type: listing.price_type,
    delivery_available: listing.delivery_available,
    health_status: listing.health_status,
  };
}

/** Species and currency are fixed once a listing exists, so they're only sent when creating. */
export function toUpdate(v: SellValues, photoKeys: string[]) {
  return {
    seller_type: v.seller_type,
    title: v.title,
    breed: orNull(v.breed),
    sex: v.sex,
    age_years: orNull(v.age_years),
    weight_kg: orNull(v.weight_kg),
    color: orNull(v.color),
    purpose: v.purpose,
    quantity: Number(v.quantity),
    description: v.description,
    video_url: orNull(v.video_url),
    region: v.region,
    district: v.district,
    public_location: orNull(v.public_location),
    contact_phone: v.contact_phone,
    exact_location: orNull(v.exact_location),
    price: v.price,
    price_type: v.price_type,
    delivery_available: v.delivery_available,
    health_status: v.health_status,
    photo_keys: photoKeys,
  } satisfies Schemas["ListingUpdate"];
}

export function toCreate(
  v: SellValues,
  photoKeys: string[],
  publish: boolean,
): Schemas["ListingCreate"] {
  return {
    ...toUpdate(v, photoKeys),
    species: v.species,
    currency: v.currency,
    publish,
  };
}
