import type { Schemas } from "@/api/client";
import districts from "@/lib/districts.json";

export type Species = Schemas["Species"];
export type Region = Schemas["Region"];
export type Currency = Schemas["Currency"];
export type District = (typeof districts)[Region][number];

export const SPECIES: Species[] = ["camel", "cattle", "sheep", "goat"];
export const SPECIES_EMOJI: Record<Species, string> = {
  camel: "🐪",
  cattle: "🐄",
  sheep: "🐑",
  goat: "🐐",
};
export const REGIONS: Region[] = ["awdal", "maroodi_jeex", "saaxil", "togdheer", "sanaag", "sool"];
export const DISTRICTS: Record<Region, string[]> = districts;
export const CURRENCIES: Currency[] = ["USD", "SLSH"];
export const SEXES: Schemas["Sex"][] = ["male", "female", "mixed"];
export const HEALTH: Schemas["HealthStatus"][] = [
  "healthy",
  "vaccinated",
  "needs_attention",
  "unknown",
];
export const PURPOSES: Schemas["Purpose"][] = [
  "meat",
  "milk",
  "breeding",
  "sacrifice",
  "export",
  "mixed",
];
export const SELLER_TYPES: Schemas["SellerType"][] = [
  "pastoralist",
  "farmer",
  "trader",
  "exporter",
  "cooperative",
];
export const PRICE_TYPES: Schemas["PriceType"][] = ["fixed", "negotiable", "accept_offers"];

export function asOneOf<T extends string>(
  values: readonly T[],
  value: string | null,
): T | undefined {
  return values.find((v) => v === value);
}

type Verifiable = Pick<
  Schemas["ListingCard"],
  "veterinarian_verified" | "inspection_completed" | "documents_uploaded"
> & {
  seller: Pick<
    Schemas["SellerSummary"],
    "phone_verified" | "identity_verified" | "business_verified"
  >;
};

/** The six admin checks behind the badge: three on the seller, three on the listing (PLAN A10). */
export function verification(listing: Verifiable) {
  const checks = [
    ["phone", listing.seller.phone_verified],
    ["identity", listing.seller.identity_verified],
    ["business", listing.seller.business_verified],
    ["vet", listing.veterinarian_verified],
    ["inspection", listing.inspection_completed],
    ["documents", listing.documents_uploaded],
  ] as const;
  const count = checks.filter(([, passed]) => passed).length;
  const tier = count <= 1 ? "0" : count <= 3 ? "1" : count <= 5 ? "2" : "3";
  return { checks, count, tier } as const;
}
