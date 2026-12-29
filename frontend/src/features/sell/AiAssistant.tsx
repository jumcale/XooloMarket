import { Sparkles } from "lucide-react";
import { useState } from "react";
import type { UseFormReturn } from "react-hook-form";

import { api, ApiError, type Schemas } from "@/api/client";
import { useAction } from "@/api/useAction";
import { Modal } from "@/components/Modal";
import { Button } from "@/components/ui/button";
import type { SellValues } from "@/features/sell/sellSchema";
import { useLanguage } from "@/i18n/useLanguage";
import { asOneOf, PURPOSES, SEXES } from "@/lib/marketplace";
import { orNull } from "@/lib/validators";

/** Suggests a title and description; the seller picks one and stays responsible for it. */
export function AiAssistant({ form }: { form: UseFormReturn<SellValues> }) {
  const { t, lang } = useLanguage();
  const [unavailable, setUnavailable] = useState(false);
  const [result, setResult] = useState<Schemas["AiTextOut"] | null>(null);
  const write = useAction(
    (body: Schemas["AiTextIn"]) => api.post("/api/v1/listings/ai-text", { body }),
    {
      onSuccess: setResult,
      onError: (error) => {
        // Not configured on this server: say so once, then get out of the way.
        if (error instanceof ApiError && error.status === 503) setUnavailable(true);
        return false;
      },
    },
  );
  if (unavailable) return null;

  const ask = () => {
    const v: Partial<SellValues> = form.getValues(); // some aren't chosen yet
    if (!v.species) return;
    const quantity = Number(v.quantity);
    const age = Number(v.age_years);
    const weight = Number(v.weight_kg);
    write.mutate({
      lang,
      species: v.species,
      breed: orNull(v.breed ?? ""),
      sex: asOneOf(SEXES, v.sex ?? null) ?? null,
      age_years: v.age_years && age >= 0 && age <= 60 ? v.age_years : null,
      weight_kg: v.weight_kg && weight > 0 && weight <= 2000 ? v.weight_kg : null,
      purpose: asOneOf(PURPOSES, v.purpose ?? null) ?? null,
      quantity: Number.isInteger(quantity) && quantity >= 1 ? quantity : null,
      notes: orNull((v.description ?? "").slice(0, 500)),
    });
  };
  const use = (title: string, description: string) => {
    const options = { shouldDirty: true, shouldValidate: true };
    form.setValue("title", title.slice(0, 120), options);
    form.setValue("description", description.slice(0, 3000), options);
    setResult(null);
  };

  return (
    <>
      <Button type="button" variant="outline" disabled={write.isPending} onClick={ask}>
        <Sparkles aria-hidden />
        {t(write.isPending ? "sell.aiWorking" : "sell.ai")}
      </Button>
      {result && (
        <Modal
          open
          title={t("sell.aiTitle")}
          description={t("sell.aiNote")}
          onOpenChange={() => {
            setResult(null);
          }}
        >
          <div className="space-y-4">
            {(["so", "en"] as const).map((l) => (
              <section key={l} lang={l} className="rounded-xl border p-3">
                <h3 className="font-semibold">{result[`title_${l}`]}</h3>
                <p className="mt-1 text-sm whitespace-pre-line">{result[`description_${l}`]}</p>
                <Button
                  type="button"
                  size="sm"
                  className="mt-3"
                  onClick={() => {
                    use(result[`title_${l}`], result[`description_${l}`]);
                  }}
                >
                  <span lang={lang}>{t("sell.aiUse")}</span>
                </Button>
              </section>
            ))}
            <Button
              type="button"
              variant="outline"
              className="w-full"
              onClick={() => {
                use(result.title_so, `${result.description_so}\n\n${result.description_en}`);
              }}
            >
              {t("sell.aiBoth")}
            </Button>
            <p className="text-sm text-muted-foreground">
              {t("sell.aiRemaining", { count: result.remaining_today })}
            </p>
          </div>
        </Modal>
      )}
    </>
  );
}
