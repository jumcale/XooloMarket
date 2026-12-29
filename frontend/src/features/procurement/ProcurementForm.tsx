import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { api, type Schemas } from "@/api/client";
import { useAction } from "@/api/useAction";
import { Modal } from "@/components/Modal";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/field";
import { useCurrentUser } from "@/features/auth/authContext";
import { useFieldError } from "@/i18n/useFieldError";
import { useLanguage } from "@/i18n/useLanguage";
import { businessToday } from "@/lib/format";
import { asOneOf, CURRENCIES, REGIONS, SEXES, SPECIES } from "@/lib/marketplace";
import {
  key,
  optionalMoney,
  optionalNumber,
  optionalText,
  orNull,
  required,
  wholeNumber,
} from "@/lib/validators";

const inOrder = (low: string, high: string) => !low || !high || Number(low) <= Number(high);

const schema = z
  .object({
    company_name: required(120, 2),
    contact_name: required(120, 2),
    species: z.enum(SPECIES, { error: key("form.required") }),
    quantity: wholeNumber(100_000),
    sex: z.string(),
    age_min_years: optionalNumber(60, true),
    age_max_years: optionalNumber(60, true),
    weight_min_kg: optionalNumber(2000),
    weight_max_kg: optionalNumber(2000),
    origin_region: z.string(),
    required_date: z.string().refine((v) => v === "" || v >= businessToday(), key("form.pastDate")),
    budget: optionalMoney,
    currency: z.enum(CURRENCIES),
    health_requirements: optionalText(500),
    documentation_requirements: optionalText(500),
  })
  .refine((v) => inOrder(v.age_min_years, v.age_max_years), {
    path: ["age_max_years"],
    error: key("error.invalid_range"),
  })
  .refine((v) => inOrder(v.weight_min_kg, v.weight_max_kg), {
    path: ["weight_max_kg"],
    error: key("error.invalid_range"),
  });
type Values = z.infer<typeof schema>;

export function ProcurementForm({ onClose }: { onClose: () => void }) {
  const { t } = useLanguage();
  const user = useCurrentUser();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      company_name: "",
      contact_name: user?.full_name ?? "",
      quantity: "",
      sex: "",
      age_min_years: "",
      age_max_years: "",
      weight_min_kg: "",
      weight_max_kg: "",
      origin_region: "",
      required_date: "",
      budget: "",
      currency: "USD",
      health_requirements: "",
      documentation_requirements: "",
    },
  });
  const fieldError = useFieldError(errors);
  const post = useAction(
    (body: Schemas["ProcurementCreate"]) => api.post("/api/v1/procurement", { body }),
    { success: "procurement.posted", onSuccess: onClose },
  );
  const submit = handleSubmit((v) => {
    post.mutate({
      company_name: v.company_name,
      contact_name: v.contact_name,
      species: v.species,
      quantity: Number(v.quantity),
      sex: asOneOf(SEXES, v.sex) ?? null,
      age_min_years: orNull(v.age_min_years),
      age_max_years: orNull(v.age_max_years),
      weight_min_kg: orNull(v.weight_min_kg),
      weight_max_kg: orNull(v.weight_max_kg),
      origin_region: asOneOf(REGIONS, v.origin_region) ?? null,
      required_date: orNull(v.required_date),
      budget: orNull(v.budget),
      currency: v.currency,
      health_requirements: orNull(v.health_requirements),
      documentation_requirements: orNull(v.documentation_requirements),
    });
  });
  const input = (
    name: keyof Values,
    label: string,
    options: {
      inputMode?: "numeric" | "decimal";
      type?: string;
      min?: string;
    } = {},
  ) => (
    <Field id={`pr-${name}`} label={label} error={fieldError(name)}>
      {(control) => <Input {...control} {...register(name)} {...options} />}
    </Field>
  );
  const optional = (label: string) => `${label} ${t("common.optional")}`;
  const pair = "grid grid-cols-2 items-start gap-3";
  const decimal = { inputMode: "decimal" } as const;

  return (
    <Modal
      open
      title={t("procurement.new")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <form noValidate className="space-y-4" onSubmit={(event) => void submit(event)}>
        {input("company_name", t("procurement.company"))}
        {input("contact_name", t("procurement.contact"))}
        <div className={pair}>
          <Field id="pr-species" label={t("home.speciesLabel")} error={fieldError("species")}>
            {(control) => (
              <Select {...control} {...register("species")}>
                <option value="">{t("form.choose")}</option>
                {SPECIES.map((s) => (
                  <option key={s} value={s}>
                    {t(`species.${s}`)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          {input("quantity", t("listing.quantity"), { inputMode: "numeric" })}
        </div>
        <div className={pair}>
          <Field id="pr-sex" label={t("listing.sex")}>
            {(control) => (
              <Select {...control} {...register("sex")}>
                <option value="">{t("common.any")}</option>
                {SEXES.map((s) => (
                  <option key={s} value={s}>
                    {t(`sex.${s}`)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field id="pr-region" label={t("procurement.origin")}>
            {(control) => (
              <Select {...control} {...register("origin_region")}>
                <option value="">{t("common.any")}</option>
                {REGIONS.map((r) => (
                  <option key={r} value={r}>
                    {t(`region.${r}`)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        <fieldset>
          <legend className="mb-1 text-sm font-semibold">
            {optional(t("procurement.ageRange"))}
          </legend>
          <div className={pair}>
            {input("age_min_years", t("procurement.min"), decimal)}
            {input("age_max_years", t("procurement.max"), decimal)}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-1 text-sm font-semibold">
            {optional(t("procurement.weightRange"))}
          </legend>
          <div className={pair}>
            {input("weight_min_kg", t("procurement.min"), decimal)}
            {input("weight_max_kg", t("procurement.max"), decimal)}
          </div>
        </fieldset>
        {input("required_date", optional(t("procurement.date")), {
          type: "date",
          min: businessToday(),
        })}
        <div className="grid grid-cols-[1fr_7rem] items-start gap-3">
          {input("budget", optional(t("procurement.budget")), decimal)}
          <Field id="pr-currency" label={t("filter.currency")}>
            {(control) => (
              <Select {...control} {...register("currency")}>
                {CURRENCIES.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        {(["health_requirements", "documentation_requirements"] as const).map((name) => (
          <Field
            key={name}
            id={`pr-${name}`}
            label={optional(
              t(name === "health_requirements" ? "procurement.health" : "procurement.docs"),
            )}
            error={fieldError(name)}
          >
            {(control) => <Textarea {...control} {...register(name)} rows={2} />}
          </Field>
        ))}
        <Button type="submit" size="lg" className="w-full" disabled={post.isPending}>
          {t(post.isPending ? "common.sending" : "procurement.submit")}
        </Button>
      </form>
    </Modal>
  );
}
