import { Check } from "lucide-react";

import { useLanguage } from "@/i18n/useLanguage";
import type { RailStep } from "@/lib/actions";
import { cn } from "@/lib/utils";

interface StatusRailProps<S extends string> {
  label: string;
  steps: RailStep<S>[];
  name: (status: S) => string;
}

/** One dot per step. Names are read out for every dot; on screen the badge names the current one. */
export function StatusRail<S extends string>({ label, steps, name }: StatusRailProps<S>) {
  const { t } = useLanguage();
  return (
    <ol aria-label={label} className="flex items-center">
      {steps.map(({ status, state }, i) => (
        <li
          key={status}
          aria-current={state === "current" ? "step" : undefined}
          title={name(status)}
          className={cn("flex items-center", i > 0 && "flex-1")}
        >
          {i > 0 && (
            <span
              aria-hidden
              className={cn("h-0.5 flex-1", state === "todo" ? "bg-border" : "bg-primary")}
            />
          )}
          <span
            aria-hidden
            className={cn(
              "flex size-5 shrink-0 items-center justify-center rounded-full border-2",
              state === "done" && "border-primary bg-primary text-primary-foreground",
              state === "current" && "border-primary bg-card",
              state === "todo" && "border-input bg-card",
            )}
          >
            {state === "done" && <Check className="size-3" />}
            {state === "current" && <span className="size-2 rounded-full bg-primary" />}
          </span>
          <span className="sr-only">
            {name(status)}
            {state === "done" && `, ${t("orders.reached")}`}
            {state === "current" && `, ${t("orders.current")}`}
          </span>
        </li>
      ))}
    </ol>
  );
}
