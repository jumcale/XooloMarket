import { ChartColumn, Info } from "lucide-react";
import { useSearchParams } from "react-router-dom";

import { summarize, useMarketPrices, type PriceRow, type PriceSummary } from "@/api/market";
import { EmptyState } from "@/components/EmptyState";
import { Card, Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/field";
import { PriceChart } from "@/features/market/PriceChart";
import { useLanguage } from "@/i18n/useLanguage";
import { formatMoney, formatMonth, formatNumber } from "@/lib/format";
import {
  asOneOf,
  CURRENCIES,
  REGIONS,
  SPECIES,
  SPECIES_EMOJI,
  type Currency,
  type Region,
  type Species,
} from "@/lib/marketplace";

function PriceTable(props: {
  caption: string;
  first: string;
  rows: (PriceSummary & { label: string })[];
  currency: Currency;
}) {
  const { t, lang } = useLanguage();
  const whole = (v: number) => formatNumber(Math.round(v), lang);
  const head = "py-2 pl-3 text-right align-bottom font-medium";
  const cell = "py-2 pl-3 text-right whitespace-nowrap tabular-nums";
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{props.caption}</caption>
        <thead className="text-muted-foreground">
          <tr className="border-b">
            <th scope="col" className="py-2 text-left align-bottom font-medium">
              {props.first}
            </th>
            <th scope="col" className={head}>
              {t("market.average")} ({props.currency})
            </th>
            <th scope="col" className={head}>
              {t("market.range")}
            </th>
            <th scope="col" className={head}>
              {t("market.samples")}
            </th>
          </tr>
        </thead>
        <tbody>
          {props.rows.map((row) => (
            <tr key={row.key} className="border-b last:border-0">
              <th scope="row" className="py-2 text-left font-medium">
                {row.label}
              </th>
              <td className={cell}>{whole(row.average)}</td>
              <td className={cell}>
                {whole(row.lowest)}
                {row.highest !== row.lowest && ` – ${whole(row.highest)}`}
              </td>
              <td className={cell}>{row.samples}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Prices(props: {
  rows: PriceRow[];
  region: Region | undefined;
  species: Species;
  currency: Currency;
  onSpecies: (species: Species) => void;
}) {
  const { t, lang } = useLanguage();
  const { rows, region, currency } = props;
  const bySpecies = summarize(rows, "species").map((s) => ({
    ...s,
    label: t(`species.${s.key as Species}`),
  }));
  const available = SPECIES.filter((s) => bySpecies.some((row) => row.key === s));
  const species = available.includes(props.species)
    ? props.species
    : (available[0] ?? props.species);
  const chosen = rows.filter((r) => r.species === species);
  const detail = region
    ? summarize(chosen, "month")
        .sort((a, b) => a.key.localeCompare(b.key))
        .map((s) => ({ ...s, label: formatMonth(s.key, lang) }))
    : summarize(chosen, "region")
        .sort((a, b) => b.average - a.average)
        .map((s) => ({ ...s, label: t(`region.${s.key as Region}`) }));
  const heading = t(region ? "market.byMonth" : "market.byRegion", {
    species: t(`species.${species}`),
    currency,
  });
  return (
    <div className="space-y-5">
      <div
        role="group"
        aria-label={t("home.speciesLabel")}
        className="grid grid-cols-2 gap-3 md:grid-cols-4"
      >
        {available.map((s) => {
          const price = bySpecies.find((row) => row.key === s);
          return (
            price && (
              <button
                key={s}
                type="button"
                aria-pressed={s === species}
                onClick={() => {
                  props.onSpecies(s);
                }}
                className="rounded-2xl border bg-card p-4 text-left aria-pressed:border-primary aria-pressed:bg-accent"
              >
                <span className="text-sm text-muted-foreground">
                  <span aria-hidden>{SPECIES_EMOJI[s]} </span>
                  {price.label}
                </span>
                <span className="block text-xl font-bold">
                  {formatMoney(Math.round(price.average), currency, lang)}
                </span>
                <span className="text-xs text-muted-foreground">
                  {t("market.samples")}: {price.samples}
                </span>
              </button>
            )
          );
        })}
      </div>
      <Card aria-labelledby="chart">
        <h2 id="chart" className="mb-4 font-semibold">
          {heading}
        </h2>
        <PriceChart data={detail} currency={currency} layout={region ? "columns" : "rows"} />
        <div className="mt-4 border-t pt-2">
          <PriceTable
            caption={heading}
            first={t(region ? "market.month" : "filter.region")}
            rows={detail}
            currency={currency}
          />
        </div>
      </Card>
      <Card aria-labelledby="all-species">
        <h2 id="all-species" className="mb-2 font-semibold">
          {t("market.table")}
        </h2>
        <PriceTable
          caption={t("market.table")}
          first={t("home.speciesLabel")}
          rows={bySpecies}
          currency={currency}
        />
      </Card>
    </div>
  );
}

export function MarketPricesPage() {
  const { t } = useLanguage();
  const [params, setParams] = useSearchParams();
  const prices = useMarketPrices();
  const region = asOneOf(REGIONS, params.get("region"));
  const currency = asOneOf(CURRENCIES, params.get("currency")) ?? "USD";
  const species = asOneOf(SPECIES, params.get("species")) ?? "camel";
  const change = (name: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    setParams(next, { replace: true, preventScrollReset: true });
  };
  return (
    <Page title={t("market.title")}>
      <p className="mb-5 flex max-w-prose gap-2 rounded-xl bg-muted px-3 py-3">
        <Info aria-hidden className="mt-0.5 size-5 shrink-0" />
        {t("market.asking")}
      </p>
      <div className="mb-5 grid max-w-md grid-cols-[1fr_8rem] gap-3">
        <Field id="market-region" label={t("filter.region")}>
          {(control) => (
            <Select
              {...control}
              value={region ?? ""}
              onChange={(event) => {
                change("region", event.target.value);
              }}
            >
              <option value="">{t("common.any")}</option>
              {REGIONS.map((r) => (
                <option key={r} value={r}>
                  {t(`region.${r}`)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field id="market-currency" label={t("filter.currency")}>
          {(control) => (
            <Select
              {...control}
              value={currency}
              onChange={(event) => {
                change("currency", event.target.value);
              }}
            >
              {CURRENCIES.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </Select>
          )}
        </Field>
      </div>
      <QueryView query={prices}>
        {(data) => {
          const rows = data.rows.filter(
            (r) => r.currency === currency && (!region || r.region === region),
          );
          return rows.length === 0 ? (
            <EmptyState
              icon={ChartColumn}
              heading="h2"
              title={t("market.empty.title")}
              description={t("market.empty.body")}
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setParams({}, { replace: true });
                  }}
                >
                  {t("common.clear")}
                </Button>
              }
            />
          ) : (
            <Prices
              rows={rows}
              region={region}
              species={species}
              currency={currency}
              onSpecies={(s) => {
                change("species", s);
              }}
            />
          );
        }}
      </QueryView>
    </Page>
  );
}
