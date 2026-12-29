import { Check, Info, X } from "lucide-react";

import type { ListingCardData } from "@/api/listings";
import { useLanguage } from "@/i18n/useLanguage";
import { verification } from "@/lib/marketplace";
import { cn } from "@/lib/utils";

/** Tier name plus six dots. Compact version for cards; the full list is below. */
export function SellerVerificationBadge({ listing }: { listing: ListingCardData }) {
  const { t } = useLanguage();
  const { checks, count, tier } = verification(listing);
  const name = t(`badge.tier.${tier}`);
  return (
    <span className="inline-flex items-center gap-1.5 text-xs" title={t("badge.honest")}>
      <span aria-hidden className="flex gap-0.5">
        {checks.map(([check], i) => (
          <span
            key={check}
            className={cn(
              "size-1.5 rounded-full",
              i < count ? "bg-primary" : "border border-input",
            )}
          />
        ))}
      </span>
      <span aria-hidden className="text-muted-foreground">
        {name}
      </span>
      <span className="sr-only">{t("badge.summary", { tier: name, count })}</span>
    </span>
  );
}

/** What exactly was checked, and by whom (CLAUDE.md rule 8). */
export function VerificationDetails({ listing }: { listing: ListingCardData }) {
  const { t } = useLanguage();
  const { checks, count, tier } = verification(listing);
  return (
    <div>
      <p className="font-medium">{t("badge.summary", { tier: t(`badge.tier.${tier}`), count })}</p>
      <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
        {checks.map(([check, passed]) => (
          <li key={check} className="flex items-center gap-2 text-sm">
            {passed ? (
              <Check aria-hidden className="size-4 shrink-0 text-primary" />
            ) : (
              <X aria-hidden className="size-4 shrink-0 text-muted-foreground" />
            )}
            <span className={passed ? "" : "text-muted-foreground"}>
              {t(`check.${check}`)}
              <span className="sr-only">: {t(passed ? "check.yes" : "check.no")}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-3 flex gap-2 text-sm text-muted-foreground">
        <Info aria-hidden className="mt-0.5 size-4 shrink-0" />
        {t("badge.honest")}
      </p>
    </div>
  );
}
