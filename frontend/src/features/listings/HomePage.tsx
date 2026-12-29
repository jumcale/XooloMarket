import { PlusCircle, Search, SearchX, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { useBrowse, useFeatured } from "@/api/listings";
import { summarize, useMarketPrices } from "@/api/market";
import { EmptyState } from "@/components/EmptyState";
import { Pagination } from "@/components/Pagination";
import { QueryView } from "@/components/QueryView";
import { cardGrid, CardGridSkeleton } from "@/components/Skeleton";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { FilterDrawer } from "@/features/listings/FilterDrawer";
import {
  countDrawerFilters,
  PAGE_SIZE,
  readFilters,
  withFilters,
} from "@/features/listings/filters";
import { ListingCard } from "@/features/listings/ListingCard";
import { useLanguage } from "@/i18n/useLanguage";
import { formatMoney } from "@/lib/format";
import { SPECIES, SPECIES_EMOJI } from "@/lib/marketplace";
import { cn } from "@/lib/utils";

function SearchBox({ initial, onSearch }: { initial: string; onSearch: (q: string) => void }) {
  const { t } = useLanguage();
  return (
    <form
      role="search"
      className="mt-5 flex max-w-xl gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        const q = new FormData(event.currentTarget).get("q");
        onSearch(typeof q === "string" ? q.trim() : "");
      }}
    >
      <Input
        type="search"
        name="q"
        maxLength={100}
        defaultValue={initial}
        aria-label={t("home.searchLabel")}
        placeholder={t("home.searchPlaceholder")}
      />
      <Button type="submit">
        <Search aria-hidden />
        {t("home.search")}
      </Button>
    </form>
  );
}

function SpeciesChips(props: {
  selected: string | undefined;
  onSelect: (s: string | null) => void;
}) {
  const { t } = useLanguage();
  return (
    <div role="group" aria-label={t("home.speciesLabel")} className="flex flex-wrap gap-2">
      {SPECIES.map((species) => {
        const active = props.selected === species;
        return (
          <button
            key={species}
            type="button"
            aria-pressed={active}
            onClick={() => {
              props.onSelect(active ? null : species);
            }}
            className={cn(
              "flex min-h-11 items-center gap-2 rounded-full border px-4 text-sm font-medium",
              active
                ? "border-primary bg-primary text-primary-foreground"
                : "bg-card hover:bg-accent",
            )}
          >
            <span aria-hidden>{SPECIES_EMOJI[species]}</span>
            {t(`species.${species}`)}
          </button>
        );
      })}
    </div>
  );
}

function Featured() {
  const { t } = useLanguage();
  const { data } = useFeatured();
  if (!data?.length) return null; // a bonus row: no skeleton or error to push the results down
  return (
    <section aria-labelledby="featured" className="mt-8">
      <h2 id="featured" className="section-label mb-3">
        {t("home.featured")}
      </h2>
      <ul className="-mx-4 flex snap-x snap-mandatory scroll-px-4 gap-3 overflow-x-auto px-4 pb-2">
        {data.map((listing) => (
          <li key={listing.id} className="flex w-60 shrink-0 snap-start *:w-full">
            <ListingCard listing={listing} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function MarketSnapshot() {
  const { t, lang } = useLanguage();
  const { data } = useMarketPrices();
  const prices = summarize(data?.rows.filter((r) => r.currency === "USD") ?? [], "species");
  if (prices.length === 0) return null;
  return (
    <section aria-labelledby="market" className="mt-8 rounded-2xl border bg-card p-4 sm:p-5">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="market" className="font-semibold">
          {t("home.marketTitle")}
        </h2>
        <Link
          to="/market-prices"
          className="flex min-h-11 items-center text-sm font-medium text-primary underline underline-offset-4"
        >
          {t("common.viewAll")}
        </Link>
      </div>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {SPECIES.map((species) => {
          const price = prices.find((p) => p.key === species);
          return (
            price && (
              <div key={species}>
                <dt className="text-sm text-muted-foreground">
                  <span aria-hidden>{SPECIES_EMOJI[species]} </span>
                  {t(`species.${species}`)}
                </dt>
                <dd className="text-lg font-semibold">
                  {formatMoney(Math.round(price.average), "USD", lang)}
                </dd>
              </div>
            )
          );
        })}
      </dl>
      <p className="mt-3 text-sm text-muted-foreground">{t("home.marketNote")}</p>
    </section>
  );
}

function HowItWorks() {
  const { t } = useLanguage();
  return (
    <section aria-labelledby="how" className="mt-10">
      <h2 id="how" className="text-lg font-semibold">
        {t("home.how.title")}
      </h2>
      <ol className="mt-3 grid gap-3 md:grid-cols-3">
        {(["1", "2", "3"] as const).map((n) => (
          <li key={n} className="flex gap-3 rounded-2xl border bg-card p-4">
            <span
              aria-hidden
              className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent font-semibold text-accent-foreground"
            >
              {n}
            </span>
            <div>
              <h3 className="font-medium">{t(`home.how.${n}.title`)}</h3>
              <p className="mt-1 text-sm text-muted-foreground">{t(`home.how.${n}.body`)}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function HomePage() {
  const { t } = useLanguage();
  const [params, setParams] = useSearchParams();
  const [filtersOpen, setFiltersOpen] = useState(false);
  const filters = readFilters(params);
  const browse = useBrowse(filters);
  const drawerCount = countDrawerFilters(params);
  const searching = params.size > 0;

  const change = (changes: Record<string, string | null>) => {
    setParams(withFilters(params, changes), { preventScrollReset: true });
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:py-10">
      <h1 className="max-w-2xl text-2xl font-semibold text-balance sm:text-4xl">
        {t("home.title")}
      </h1>
      <p className="mt-2 max-w-prose text-pretty text-muted-foreground">{t("home.body")}</p>
      <SearchBox
        key={filters.q ?? ""}
        initial={filters.q ?? ""}
        onSearch={(q) => {
          change({ q: q || null, sort: q ? "relevance" : null });
        }}
      />
      <div className="mt-4">
        <SpeciesChips
          selected={filters.species ?? undefined}
          onSelect={(species) => {
            change({ species });
          }}
        />
      </div>

      {!searching && (
        <>
          <Featured />
          <MarketSnapshot />
        </>
      )}

      <section aria-labelledby="results" className="mt-8">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 id="results" aria-live="polite" className="mr-auto font-semibold">
            {t("home.results", { count: browse.data?.total ?? "…" })}
          </h2>
          <Select
            aria-label={t("home.sort")}
            className="w-auto"
            value={filters.sort}
            onChange={(event) => {
              change({
                sort: event.target.value === "newest" ? null : event.target.value,
              });
            }}
          >
            <option value="newest">{t("sort.newest")}</option>
            <option value="price_asc">{t("sort.price_asc")}</option>
            <option value="price_desc">{t("sort.price_desc")}</option>
            {filters.q && <option value="relevance">{t("sort.relevance")}</option>}
          </Select>
          <Button
            variant="outline"
            onClick={() => {
              setFiltersOpen(true);
            }}
          >
            <SlidersHorizontal aria-hidden />
            {t("home.filters")}
            {drawerCount > 0 && ` (${String(drawerCount)})`}
          </Button>
        </div>
        <QueryView query={browse} skeleton={<CardGridSkeleton />}>
          {(page) =>
            page.items.length === 0 ? (
              <EmptyState
                icon={SearchX}
                heading="h2"
                title={t("home.empty.title")}
                description={t("home.empty.body")}
                action={
                  <Button
                    variant="outline"
                    onClick={() => {
                      setParams({}, { preventScrollReset: true });
                    }}
                  >
                    {t("common.clear")}
                  </Button>
                }
              />
            ) : (
              <>
                <ul className={cn(cardGrid, browse.isPlaceholderData && "opacity-60")}>
                  {page.items.map((listing) => (
                    <li key={listing.id} className="flex *:w-full">
                      <ListingCard listing={listing} />
                    </li>
                  ))}
                </ul>
                <Pagination
                  page={page.page}
                  limit={PAGE_SIZE}
                  total={page.total}
                  onPage={(n) => {
                    setParams(withFilters(params, { page: n > 1 ? String(n) : null }));
                    document.getElementById("results")?.scrollIntoView();
                  }}
                />
              </>
            )
          }
        </QueryView>
      </section>

      <HowItWorks />
      <section className="mt-8 flex flex-col items-start gap-4 rounded-2xl bg-primary p-5 text-primary-foreground sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold">{t("home.sellCta.title")}</h2>
          <p className="mt-1">{t("home.sellCta.body")}</p>
        </div>
        <Button asChild variant="secondary">
          <Link to="/sell">
            <PlusCircle aria-hidden />
            {t("home.sellCta.action")}
          </Link>
        </Button>
      </section>

      {filtersOpen && (
        <FilterDrawer
          params={params}
          onClose={() => {
            setFiltersOpen(false);
          }}
          onApply={(changes) => {
            setFiltersOpen(false);
            change(changes);
          }}
        />
      )}
    </div>
  );
}
