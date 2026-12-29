import { useState } from "react";

import { Modal } from "@/components/Modal";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select } from "@/components/ui/field";
import { clearedDrawer } from "@/features/listings/filters";
import { useDistrictName } from "@/features/listings/useDistrictName";
import { useLanguage } from "@/i18n/useLanguage";
import {
  asOneOf,
  CURRENCIES,
  DISTRICTS,
  REGIONS,
  type Currency,
  type Region,
} from "@/lib/marketplace";

interface FilterDrawerProps {
  params: URLSearchParams;
  onClose: () => void;
  onApply: (changes: Record<string, string | null>) => void;
}

/** Mounted only while open, so it always starts from the URL. */
export function FilterDrawer({ params, onClose, onApply }: FilterDrawerProps) {
  const { t } = useLanguage();
  const districtName = useDistrictName();
  const [region, setRegion] = useState<Region | "">(asOneOf(REGIONS, params.get("region")) ?? "");
  const [district, setDistrict] = useState(params.get("district") ?? "");
  const [currency, setCurrency] = useState<Currency | "">(
    asOneOf(CURRENCIES, params.get("currency")) ?? "",
  );
  const [maxPrice, setMaxPrice] = useState(params.get("max_price") ?? "");
  const [verified, setVerified] = useState(params.get("verified_only") === "true");
  const [delivery, setDelivery] = useState(params.get("delivery") === "true");
  const priceValid = maxPrice === "" || /^\d+(\.\d{1,2})?$/.test(maxPrice);

  return (
    <Modal
      open
      title={t("home.filters")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (!priceValid) return;
          onApply({
            region: region || null,
            district: region ? district : null,
            // 500 means very different things in USD and SLSH, so a price needs a currency.
            currency: currency || (maxPrice ? "USD" : null),
            max_price: maxPrice || null,
            verified_only: verified ? "true" : null,
            delivery: delivery ? "true" : null,
          });
        }}
      >
        <div className="grid grid-cols-2 gap-3">
          <Field id="filter-region" label={t("filter.region")}>
            {(control) => (
              <Select
                {...control}
                value={region}
                onChange={(event) => {
                  setRegion(asOneOf(REGIONS, event.target.value) ?? "");
                  setDistrict("");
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
          <Field id="filter-district" label={t("filter.district")}>
            {(control) => (
              <Select
                {...control}
                value={district}
                disabled={!region}
                onChange={(event) => {
                  setDistrict(event.target.value);
                }}
              >
                <option value="">{t("common.any")}</option>
                {region &&
                  DISTRICTS[region].map((d) => (
                    <option key={d} value={d}>
                      {districtName(d)}
                    </option>
                  ))}
              </Select>
            )}
          </Field>
        </div>
        <div className="grid grid-cols-[1fr_7rem] items-start gap-3">
          <Field
            id="filter-price"
            label={t("filter.maxPrice")}
            error={priceValid ? undefined : t("form.money")}
          >
            {(control) => (
              <Input
                {...control}
                inputMode="decimal"
                value={maxPrice}
                onChange={(event) => {
                  setMaxPrice(event.target.value.trim());
                }}
              />
            )}
          </Field>
          <Field id="filter-currency" label={t("filter.currency")}>
            {(control) => (
              <Select
                {...control}
                value={currency || (maxPrice ? "USD" : "")}
                onChange={(event) => {
                  setCurrency(asOneOf(CURRENCIES, event.target.value) ?? "");
                }}
              >
                {!maxPrice && <option value="">{t("common.any")}</option>}
                {CURRENCIES.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        <Checkbox
          label={t("filter.verified")}
          checked={verified}
          onChange={(event) => {
            setVerified(event.target.checked);
          }}
        />
        <Checkbox
          label={t("filter.delivery")}
          checked={delivery}
          onChange={(event) => {
            setDelivery(event.target.checked);
          }}
        />
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              onApply(clearedDrawer);
            }}
          >
            {t("common.clear")}
          </Button>
          <Button type="submit">{t("common.apply")}</Button>
        </div>
      </form>
    </Modal>
  );
}
