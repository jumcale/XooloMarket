import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { useLanguage } from "@/i18n/useLanguage";
import { money } from "@/lib/validators";

interface AmountFormProps {
  id: string;
  label: string;
  submitLabel: string;
  busy: boolean;
  onSubmit: (amount: string) => void;
  onCancel: () => void;
}

/** One inline money field, for counter-offers and transport quotes. */
export function AmountForm(props: AmountFormProps) {
  const { id, label, submitLabel, busy, onSubmit, onCancel } = props;
  const { t } = useLanguage();
  const [amount, setAmount] = useState("");
  const [invalid, setInvalid] = useState(false);
  return (
    <form
      noValidate
      className="w-full space-y-3 rounded-xl bg-muted p-3"
      onSubmit={(event) => {
        event.preventDefault();
        const parsed = money.safeParse(amount);
        setInvalid(!parsed.success);
        if (parsed.success) onSubmit(parsed.data);
      }}
    >
      <Field id={id} label={label} error={invalid ? t("form.money") : undefined}>
        {(control) => (
          <Input
            {...control}
            autoFocus
            inputMode="decimal"
            value={amount}
            onChange={(event) => {
              setAmount(event.target.value);
            }}
          />
        )}
      </Field>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? t("common.sending") : submitLabel}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          {t("common.cancel")}
        </Button>
      </div>
    </form>
  );
}
