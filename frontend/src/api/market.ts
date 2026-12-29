import { useQuery } from "@tanstack/react-query";

import { api, type Schemas } from "@/api/client";

export type PriceRow = Schemas["MarketPriceRow"];

export function useMarketPrices() {
  return useQuery({
    queryKey: ["market", "prices"],
    queryFn: ({ signal }) => api.get("/api/v1/market/prices", { query: { months: 6 }, signal }),
    staleTime: 10 * 60_000, // the server caches for 10 minutes too
  });
}

export interface PriceSummary {
  key: string;
  average: number;
  lowest: number;
  highest: number;
  samples: number;
}

/** Combine rows into one summary per group, weighting averages by how many listings each covers.
 *  For display only. Never pass rows in different currencies. */
export function summarize(rows: PriceRow[], by: "species" | "region" | "month"): PriceSummary[] {
  const groups = new Map<string, PriceRow[]>();
  for (const row of rows) groups.set(row[by], [...(groups.get(row[by]) ?? []), row]);
  return [...groups].map(([key, group]) => {
    const samples = group.reduce((sum, r) => sum + r.sample_count, 0);
    return {
      key,
      samples,
      average: group.reduce((sum, r) => sum + Number(r.avg_price) * r.sample_count, 0) / samples,
      lowest: Math.min(...group.map((r) => Number(r.min_price))),
      highest: Math.max(...group.map((r) => Number(r.max_price))),
    };
  });
}
