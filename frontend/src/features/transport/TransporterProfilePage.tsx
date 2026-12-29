import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";

import { api, type Schemas } from "@/api/client";
import { useMyTransporterProfile, type Transporter } from "@/api/trade";
import { useAction } from "@/api/useAction";
import { Card, Page } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select } from "@/components/ui/field";
import { useCurrentUser } from "@/features/auth/authContext";
import { TransportTabs } from "@/features/transport/TransportTabs";
import { useFieldError } from "@/i18n/useFieldError";
import { useLanguage, type TranslationKey } from "@/i18n/useLanguage";
import { CURRENCIES, REGIONS } from "@/lib/marketplace";
import { key, optionalText, orNull, phone, required } from "@/lib/validators";

const rate = z
  .string()
  .trim()
  .refine(
    (v) => v === "" || (/^\d{1,7}(\.\d{1,2})?$/.test(v) && Number(v) <= 1_000_000),
    key("form.number"),
  );
const schema = z.object({
  business_name: required(120, 2),
  owner_name: required(120, 2),
  phone,
  vehicle_info: optionalText(200),
  vehicle_capacity: optionalText(100),
  service_areas: z.array(z.enum(REGIONS)).min(1, key("tp.areas")),
  base_rate: rate,
  rate_per_km: rate,
  currency: z.enum(CURRENCIES),
  active: z.boolean(),
});
type Values = z.infer<typeof schema>;

function ProfileForm({ profile }: { profile: Transporter | null }) {
  const { t } = useLanguage();
  const user = useCurrentUser();
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      business_name: profile?.business_name ?? "",
      owner_name: profile?.owner_name ?? user?.full_name ?? "",
      // Not prefilled from the account: that number is private and this one is public.
      phone: profile?.phone ?? "",
      vehicle_info: profile?.vehicle_info ?? "",
      vehicle_capacity: profile?.vehicle_capacity ?? "",
      service_areas: profile?.service_areas ?? [],
      base_rate: profile?.base_rate ?? "",
      rate_per_km: profile?.rate_per_km ?? "",
      currency: profile?.currency ?? "USD",
      active: profile?.active ?? true,
    },
  });
  const fieldError = useFieldError(errors);
  const save = useAction(
    (body: Schemas["TransporterProfileIn"]) => api.put("/api/v1/me/transporter-profile", { body }),
    {
      success: "tp.saved",
      onSuccess: () => void navigate("/transport/requests"),
    },
  );
  const submit = handleSubmit((v) => {
    save.mutate({
      ...v,
      vehicle_info: orNull(v.vehicle_info),
      vehicle_capacity: orNull(v.vehicle_capacity),
      base_rate: orNull(v.base_rate),
      rate_per_km: orNull(v.rate_per_km),
    });
  });
  const text = (
    name:
      | "business_name"
      | "owner_name"
      | "phone"
      | "vehicle_info"
      | "vehicle_capacity"
      | "base_rate"
      | "rate_per_km",
    label: TranslationKey,
    options: { optional?: boolean; inputMode?: "tel" | "decimal" } = {},
  ) => (
    <Field
      id={`tp-${name}`}
      label={options.optional ? `${t(label)} ${t("common.optional")}` : t(label)}
      error={fieldError(name)}
    >
      {(control) => <Input {...control} {...register(name)} inputMode={options.inputMode} />}
    </Field>
  );
  const areasError = fieldError("service_areas");
  return (
    <form noValidate className="space-y-4" onSubmit={(event) => void submit(event)}>
      {profile && (
        <Card>
          <p>{t(profile.verified ? "tp.verified" : "tp.pending")}</p>
        </Card>
      )}
      <p className="text-muted-foreground">{t("tp.intro")}</p>
      {text("business_name", "tp.business")}
      {text("owner_name", "tp.owner")}
      {text("phone", "tp.phone", { inputMode: "tel" })}
      <fieldset aria-describedby={areasError ? "areas-error" : undefined}>
        <legend className="text-sm font-medium">{t("transport.areas")}</legend>
        <div className="grid grid-cols-2 gap-x-3">
          {REGIONS.map((r) => (
            <Checkbox key={r} value={r} label={t(`region.${r}`)} {...register("service_areas")} />
          ))}
        </div>
        {areasError && (
          <p id="areas-error" className="text-sm text-destructive">
            {areasError}
          </p>
        )}
      </fieldset>
      {text("vehicle_info", "transport.vehicle", { optional: true })}
      {text("vehicle_capacity", "transport.capacity", { optional: true })}
      <div className="grid grid-cols-2 items-start gap-3">
        {text("base_rate", "transport.baseRate", {
          optional: true,
          inputMode: "decimal",
        })}
        {text("rate_per_km", "transport.perKm", {
          optional: true,
          inputMode: "decimal",
        })}
      </div>
      <Field id="tp-currency" label={t("filter.currency")}>
        {(control) => (
          <Select {...control} {...register("currency")}>
            {CURRENCIES.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </Select>
        )}
      </Field>
      <Checkbox label={t("tp.active")} {...register("active")} />
      <Button type="submit" size="lg" className="w-full" disabled={save.isPending}>
        {t(save.isPending ? "common.saving" : "common.save")}
      </Button>
    </form>
  );
}

export function TransporterProfilePage() {
  const { t } = useLanguage();
  const profile = useMyTransporterProfile();
  return (
    <Page title={t("transport.profile")} narrow>
      <TransportTabs />
      <QueryView query={profile}>{(data) => <ProfileForm profile={data} />}</QueryView>
    </Page>
  );
}
