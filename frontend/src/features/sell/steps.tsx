import { Lock } from "lucide-react";
import type { ReactNode } from "react";
import { useWatch, type UseFormReturn } from "react-hook-form";

import { Card, Facts } from "@/components/Page";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/field";
import { Thumb } from "@/features/listings/ListingCard";
import { useDistrictName } from "@/features/listings/useDistrictName";
import { AiAssistant } from "@/features/sell/AiAssistant";
import type { SellValues } from "@/features/sell/sellSchema";
import type { Photos } from "@/features/sell/usePhotos";
import { useFieldError } from "@/i18n/useFieldError";
import { useLanguage } from "@/i18n/useLanguage";
import { formatMoney } from "@/lib/format";
import {
  CURRENCIES,
  DISTRICTS,
  HEALTH,
  PRICE_TYPES,
  PURPOSES,
  REGIONS,
  SELLER_TYPES,
  SEXES,
  SPECIES,
  SPECIES_EMOJI,
} from "@/lib/marketplace";

export type SellForm = UseFormReturn<SellValues>;
interface StepProps {
  form: SellForm;
  /** Editing an existing listing: its species and currency can't change. */
  editing: boolean;
}

/** A label + select whose options come from translations. */
function Choice(props: {
  form: SellForm;
  name: keyof SellValues;
  label: string;
  hint?: string;
  disabled?: boolean;
  onChange?: () => void;
  options: [value: string, label: string][];
}) {
  const { t } = useLanguage();
  const { form, name, options, disabled, onChange } = props;
  const fieldError = useFieldError(form.formState.errors);
  return (
    <Field id={`sell-${name}`} label={props.label} hint={props.hint} error={fieldError(name)}>
      {(control) => (
        <Select
          {...control}
          {...form.register(name, onChange ? { onChange } : {})}
          // `aria-disabled` styling only: a truly disabled field would drop its value from the form.
          {...(disabled
            ? {
                "aria-disabled": true,
                onMouseDown: preventDefault,
                onKeyDown: preventDefault,
                tabIndex: -1,
              }
            : {})}
        >
          {/* Not `disabled`: browsers would then quietly preselect the first real option. */}
          <option value="">{t("form.choose")}</option>
          {options.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      )}
    </Field>
  );
}
const preventDefault = (event: { preventDefault: () => void }) => {
  event.preventDefault();
};

function TextField(props: {
  form: SellForm;
  name: keyof SellValues;
  label: string;
  hint?: string;
  optional?: boolean;
  rows?: number;
  inputMode?: "numeric" | "decimal" | "tel" | "url";
}) {
  const { t } = useLanguage();
  const { form, name, label, hint, optional, rows, inputMode } = props;
  const fieldError = useFieldError(form.formState.errors);
  return (
    <Field
      id={`sell-${name}`}
      label={optional ? `${label} ${t("common.optional")}` : label}
      hint={hint}
      error={fieldError(name)}
    >
      {(control) =>
        rows ? (
          <Textarea {...control} {...form.register(name)} rows={rows} />
        ) : (
          <Input {...control} {...form.register(name)} inputMode={inputMode} />
        )
      }
    </Field>
  );
}

export function TypeStep({ form, editing }: StepProps) {
  const { t } = useLanguage();
  const fieldError = useFieldError(form.formState.errors);
  const error = fieldError("species");
  return (
    <div className="space-y-5">
      <fieldset aria-describedby={error ? "species-error" : undefined}>
        <legend className="mb-2 text-sm font-medium">{t("sell.species")}</legend>
        <div className="grid grid-cols-2 gap-3">
          {SPECIES.map((species) => (
            <label
              key={species}
              className="flex min-h-24 cursor-pointer flex-col items-center justify-center gap-1 rounded-2xl border bg-card p-3 font-medium has-checked:border-primary has-checked:bg-accent has-disabled:cursor-default has-focus-visible:outline-2 has-focus-visible:outline-ring"
            >
              <input
                type="radio"
                value={species}
                className="sr-only"
                {...form.register("species")}
                onClick={editing ? preventDefault : undefined}
              />
              <span aria-hidden className="text-4xl">
                {SPECIES_EMOJI[species]}
              </span>
              {t(`species.${species}`)}
            </label>
          ))}
        </div>
        {error && (
          <p id="species-error" className="mt-2 text-sm text-destructive">
            {error}
          </p>
        )}
        {editing && <p className="mt-2 text-sm text-muted-foreground">{t("sell.speciesLocked")}</p>}
      </fieldset>
      <Choice
        form={form}
        name="seller_type"
        label={t("sell.sellerType")}
        options={SELLER_TYPES.map((v) => [v, t(`sellerType.${v}`)])}
      />
    </div>
  );
}

export function InfoStep({ form }: StepProps) {
  const { t } = useLanguage();
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 items-start gap-3">
        <Choice
          form={form}
          name="sex"
          label={t("listing.sex")}
          options={SEXES.map((v) => [v, t(`sex.${v}`)])}
        />
        <Choice
          form={form}
          name="purpose"
          label={t("listing.purpose")}
          options={PURPOSES.map((v) => [v, t(`purpose.${v}`)])}
        />
        <TextField form={form} name="quantity" label={t("sell.quantity")} inputMode="numeric" />
        <TextField form={form} name="breed" label={t("listing.breed")} optional />
        <TextField
          form={form}
          name="age_years"
          label={t("sell.age")}
          optional
          inputMode="decimal"
        />
        <TextField
          form={form}
          name="weight_kg"
          label={t("sell.weight")}
          optional
          inputMode="decimal"
        />
      </div>
      <TextField form={form} name="color" label={t("listing.color")} optional />
      <AiAssistant form={form} />
      <TextField form={form} name="title" label={t("sell.title")} hint={t("sell.titleHint")} />
      <TextField form={form} name="description" label={t("sell.description")} optional rows={5} />
      <TextField form={form} name="video_url" label={t("sell.video")} optional inputMode="url" />
    </div>
  );
}

export function LocationStep({ form }: StepProps) {
  const { t } = useLanguage();
  const districtName = useDistrictName();
  // Undefined until the seller picks one.
  const region = useWatch({ control: form.control, name: "region" }) as
    SellValues["region"] | undefined;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 items-start gap-3">
        <Choice
          form={form}
          name="region"
          label={t("filter.region")}
          options={REGIONS.map((v) => [v, t(`region.${v}`)])}
          onChange={() => {
            form.setValue("district", "");
          }}
        />
        <Choice
          key={region}
          form={form}
          name="district"
          label={t("filter.district")}
          options={region ? DISTRICTS[region].map((v) => [v, districtName(v)]) : []}
        />
      </div>
      <TextField
        form={form}
        name="public_location"
        label={t("sell.publicLocation")}
        hint={t("sell.publicLocationHint")}
        optional
      />
      <section
        aria-labelledby="private"
        className="space-y-4 rounded-2xl border border-dashed border-input bg-muted p-4"
      >
        <div className="flex gap-3">
          <Lock aria-hidden className="mt-0.5 size-5 shrink-0" />
          <div>
            <h3 id="private" className="font-medium">
              {t("sell.privateTitle")}
            </h3>
            <p className="mt-1 text-sm text-muted-foreground">{t("sell.privateNote")}</p>
          </div>
        </div>
        <TextField form={form} name="contact_phone" label={t("sell.phone")} inputMode="tel" />
        <TextField
          form={form}
          name="exact_location"
          label={t("sell.exactLocation")}
          optional
          rows={2}
        />
      </section>
    </div>
  );
}

export function PriceStep({ form, editing }: StepProps) {
  const { t } = useLanguage();
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-[1fr_7rem] items-start gap-3">
        <TextField form={form} name="price" label={t("sell.price")} inputMode="decimal" />
        <Choice
          form={form}
          name="currency"
          label={t("filter.currency")}
          disabled={editing}
          options={CURRENCIES.map((v) => [v, v])}
        />
      </div>
      <Choice
        form={form}
        name="price_type"
        label={t("sell.priceType")}
        options={PRICE_TYPES.map((v) => [v, t(`priceType.${v}`)])}
      />
      <Checkbox label={t("sell.deliveryAvailable")} {...form.register("delivery_available")} />
    </div>
  );
}

export function HealthStep({ form }: StepProps) {
  const { t } = useLanguage();
  return (
    <div className="space-y-4">
      <Choice
        form={form}
        name="health_status"
        label={t("sell.health")}
        hint={t("sell.healthNote")}
        options={HEALTH.map((v) => [v, t(`health.${v}`)])}
      />
      <section aria-labelledby="documents" className="rounded-2xl border bg-muted p-4">
        <h3 id="documents" className="font-medium">
          {t("sell.documentsTitle")}
        </h3>
        <p className="mt-1 text-sm text-muted-foreground">{t("sell.documentsNote")}</p>
      </section>
    </div>
  );
}

export function PreviewStep({ form, photos }: { form: SellForm; photos: Photos }) {
  const { t, lang } = useLanguage();
  const districtName = useDistrictName();
  const v = form.getValues();
  const facts: [string, ReactNode][] = [
    [t("listing.breed"), v.breed || t("common.unknown")],
    [t("listing.sex"), t(`sex.${v.sex}`)],
    [
      t("listing.age"),
      v.age_years ? t("common.years", { count: v.age_years }) : t("common.unknown"),
    ],
    [
      t("listing.weight"),
      v.weight_kg ? t("common.kg", { count: v.weight_kg }) : t("common.unknown"),
    ],
    [t("listing.purpose"), t(`purpose.${v.purpose}`)],
    [t("listing.quantity"), v.quantity],
    [
      t("listing.location"),
      `${v.public_location || districtName(v.district)}, ${t(`region.${v.region}`)}`,
    ],
    [t("listing.healthReported"), t(`health.${v.health_status}`)],
    [t("listing.delivery"), t(v.delivery_available ? "common.yes" : "common.no")],
  ];
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">{t("sell.previewNote")}</p>
      <Card className="space-y-4">
        <Thumb
          url={photos.photos[0]?.url ?? null}
          species={v.species}
          className="aspect-4/3 w-full rounded-xl"
        />
        <div>
          <h3 className="text-xl font-semibold break-words">{v.title}</h3>
          <p className="mt-1 text-lg font-bold text-primary">
            {formatMoney(v.price, v.currency, lang)}{" "}
            <span className="text-sm font-normal text-muted-foreground">
              {t("listing.perHead")}
            </span>
          </p>
          <p className="text-sm text-muted-foreground">{t(`priceType.${v.price_type}`)}</p>
        </div>
        <Facts items={facts} />
        <p className="break-words whitespace-pre-line">
          {v.description || t("listing.noDescription")}
        </p>
      </Card>
      <Card className="flex gap-3">
        <Lock aria-hidden className="mt-0.5 size-5 shrink-0" />
        <div className="min-w-0">
          <h3 className="text-sm font-medium">{t("sell.privateTitle")}</h3>
          <p className="mt-1 break-words">
            {v.contact_phone}
            {v.exact_location && `, ${v.exact_location}`}
          </p>
        </div>
      </Card>
    </div>
  );
}
