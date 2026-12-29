import { zodResolver } from "@hookform/resolvers/zod";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { api, type Schemas } from "@/api/client";
import type { ListingDetailData } from "@/api/listings";
import { useAction } from "@/api/useAction";
import { Modal } from "@/components/Modal";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Textarea } from "@/components/ui/field";
import { useFieldError } from "@/i18n/useFieldError";
import { useLanguage } from "@/i18n/useLanguage";
import { businessToday, formatMoney, multiplyMoney } from "@/lib/format";
import { key, money, optionalText, orNull, wholeNumber } from "@/lib/validators";

interface MakeOfferModalProps {
  listing: ListingDetailData;
  onClose: () => void;
  onSent: () => void;
}

export function MakeOfferModal({ listing, onClose, onSent }: MakeOfferModalProps) {
  const { t, lang } = useLanguage();
  const max = listing.quantity_available;
  const fixed = listing.price_type === "fixed";
  const today = businessToday();
  const schema = z.object({
    quantity: wholeNumber(max, "form.quantityRange"),
    amount: fixed ? z.string() : money,
    message: optionalText(500),
    desired_date: z.string().refine((v) => v === "" || v >= today, key("form.pastDate")),
    delivery_required: z.boolean(),
  });
  type Values = z.infer<typeof schema>;
  const {
    register,
    handleSubmit,
    control: formControl,
    formState: { errors },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      quantity: "1",
      amount: "",
      message: "",
      desired_date: "",
      delivery_required: false,
    },
  });
  const fieldError = useFieldError(errors, { max });
  const quantityText = useWatch({ control: formControl, name: "quantity" });
  const quantity = /^\d{1,6}$/.test(quantityText) ? Number(quantityText) : 1;
  const asking = multiplyMoney(listing.price, quantity);

  const send = useAction(
    (body: Schemas["OfferCreate"]) =>
      api.post("/api/v1/listings/{listing_id}/offers", {
        path: { listing_id: listing.id },
        body,
      }),
    { success: "offerForm.sent", onSuccess: onSent },
  );
  const submit = handleSubmit((values) => {
    send.mutate({
      quantity: Number(values.quantity),
      amount: fixed ? asking : values.amount.trim(),
      message: orNull(values.message),
      desired_date: orNull(values.desired_date),
      delivery_required: values.delivery_required,
    });
  });
  const askingText = { amount: formatMoney(asking, listing.currency, lang) };

  return (
    <Modal
      open
      title={t("offerForm.title", { title: listing.title })}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <form noValidate className="space-y-4" onSubmit={(event) => void submit(event)}>
        <Field
          id="offer-quantity"
          label={t("offerForm.quantity")}
          hint={t("offerForm.quantityHint", { count: max })}
          error={fieldError("quantity")}
        >
          {(control) => <Input {...control} {...register("quantity")} inputMode="numeric" />}
        </Field>
        {fixed ? (
          <p className="rounded-xl bg-muted px-3 py-3 font-medium">
            {t("offerForm.fixedHint", askingText)}
          </p>
        ) : (
          <Field
            id="offer-amount"
            label={t("offerForm.amount", { currency: listing.currency })}
            hint={t("offerForm.amountHint", askingText)}
            error={fieldError("amount")}
          >
            {(control) => <Input {...control} {...register("amount")} inputMode="decimal" />}
          </Field>
        )}
        <Field
          id="offer-message"
          label={`${t("offerForm.message")} ${t("common.optional")}`}
          error={fieldError("message")}
        >
          {(control) => <Textarea {...control} {...register("message")} rows={2} />}
        </Field>
        <Field
          id="offer-date"
          label={`${t("offerForm.date")} ${t("common.optional")}`}
          error={fieldError("desired_date")}
        >
          {(control) => (
            <Input {...control} {...register("desired_date")} type="date" min={today} />
          )}
        </Field>
        <Checkbox label={t("offerForm.delivery")} {...register("delivery_required")} />
        <Button type="submit" size="lg" className="w-full" disabled={send.isPending}>
          {t(send.isPending ? "common.sending" : "offerForm.submit")}
        </Button>
      </form>
    </Modal>
  );
}
