import type { BrowseQuery } from "@/api/listings";
import { asOneOf, CURRENCIES, DISTRICTS, REGIONS, SPECIES } from "@/lib/marketplace";

export const SORTS = ["newest", "price_asc", "price_desc", "relevance"] as const;
export const PAGE_SIZE = 20;
const DRAWER_KEYS = ["region", "district", "max_price", "currency", "verified_only", "delivery"];

/** The URL is the only place filters live, so searches can be shared and Back works. Anything
 *  invalid in it is ignored rather than sent to the server. */
export function readFilters(params: URLSearchParams): BrowseQuery {
  const region = asOneOf(REGIONS, params.get("region"));
  const district = region && asOneOf(DISTRICTS[region], params.get("district"));
  const maxPrice = params.get("max_price") ?? "";
  const page = Number(params.get("page"));
  return {
    q: params.get("q")?.trim().slice(0, 100) || undefined,
    species: asOneOf(SPECIES, params.get("species")),
    region,
    district,
    max_price: /^\d+(\.\d{1,2})?$/.test(maxPrice) && Number(maxPrice) > 0 ? maxPrice : undefined,
    currency: asOneOf(CURRENCIES, params.get("currency")),
    verified_only: params.get("verified_only") === "true" || undefined,
    delivery: params.get("delivery") === "true" || undefined,
    sort: asOneOf(SORTS, params.get("sort")) ?? "newest",
    page: Number.isInteger(page) && page >= 1 && page <= 1000 ? page : 1,
    limit: PAGE_SIZE,
  } as BrowseQuery;
}

/** Change some filters; `null` removes one. Any change except paging goes back to page 1. */
export function withFilters(
  params: URLSearchParams,
  changes: Record<string, string | null>,
): URLSearchParams {
  const next = new URLSearchParams(params);
  if (!("page" in changes)) next.delete("page");
  for (const [name, value] of Object.entries(changes)) {
    if (value) next.set(name, value);
    else next.delete(name);
  }
  return next;
}

export function countDrawerFilters(params: URLSearchParams): number {
  return DRAWER_KEYS.filter((name) => params.get(name)).length;
}

export const clearedDrawer = Object.fromEntries(DRAWER_KEYS.map((name) => [name, null]));
