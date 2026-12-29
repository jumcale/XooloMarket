import { Star } from "lucide-react";

import { useLanguage } from "@/i18n/useLanguage";
import { cn } from "@/lib/utils";

const FIVE = [1, 2, 3, 4, 5];

/** A radio group, so it works with arrow keys and screen readers. */
export function StarInput(props: {
  name: string;
  label: string;
  value: number;
  onChange: (value: number) => void;
}) {
  const { name, label, value, onChange } = props;
  const { t } = useLanguage();
  return (
    <fieldset className="flex flex-wrap items-center justify-between gap-x-3">
      <legend className="float-left text-sm font-medium">{label}</legend>
      <div className="flex">
        {FIVE.map((n) => (
          <label
            key={n}
            className="flex size-11 cursor-pointer items-center justify-center rounded-lg has-focus-visible:outline-2 has-focus-visible:outline-ring"
          >
            <input
              type="radio"
              name={name}
              value={n}
              checked={value === n}
              onChange={() => {
                onChange(n);
              }}
              className="sr-only"
            />
            <span className="sr-only">{t("review.stars", { count: n })}</span>
            <Star
              aria-hidden
              className={cn("size-6", n <= value ? "fill-amber-500 text-amber-600" : "text-input")}
            />
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function StarRating({ value }: { value: number }) {
  const { t } = useLanguage();
  return (
    <span className="inline-flex">
      <span className="sr-only">{t("review.stars", { count: value })}</span>
      {FIVE.map((n) => (
        <Star
          key={n}
          aria-hidden
          className={cn("size-4", n <= value ? "fill-amber-500 text-amber-600" : "text-input")}
        />
      ))}
    </span>
  );
}
