import { Heart, MapPin, Sparkles, Truck } from "lucide-react";
import { Link } from "react-router-dom";

import { useToggleFavorite, type ListingCardData } from "@/api/listings";
import { StatusBadge } from "@/components/StatusBadge";
import { useLanguage } from "@/i18n/useLanguage";
import { formatMoney } from "@/lib/format";
import { SPECIES_EMOJI } from "@/lib/marketplace";
import { cn } from "@/lib/utils";
import { useRequireAuthAction } from "@/routes/useRequireAuthAction";
import { SellerVerificationBadge } from "@/features/listings/SellerVerificationBadge";
import { useDistrictName } from "@/features/listings/useDistrictName";

export function FavoriteButton({
  listing,
  className,
}: {
  listing: ListingCardData;
  className?: string;
}) {
  const { t } = useLanguage();
  const requireAuth = useRequireAuthAction();
  const { isFavorite, toggle } = useToggleFavorite(listing);
  return (
    <button
      type="button"
      aria-pressed={isFavorite}
      aria-label={`${t("listing.favorite")}: ${listing.title}`}
      onClick={requireAuth(toggle)}
      className={cn(
        "flex size-11 items-center justify-center rounded-full border bg-card/95 text-foreground hover:bg-accent",
        className,
      )}
    >
      <Heart
        aria-hidden
        className={cn(
          "size-5",
          isFavorite && "fill-red-600 text-red-600 dark:fill-red-400 dark:text-red-400",
        )}
      />
    </button>
  );
}

export function Thumb({
  url,
  species,
  className,
}: {
  url: string | null;
  species: ListingCardData["species"];
  className?: string;
}) {
  return url ? (
    <img src={url} alt="" loading="lazy" className={cn("bg-muted object-cover", className)} />
  ) : (
    <span
      aria-hidden
      className={cn("flex items-center justify-center bg-muted text-4xl", className)}
    >
      {SPECIES_EMOJI[species]}
    </span>
  );
}

export function ListingCard({ listing }: { listing: ListingCardData }) {
  const { t, lang } = useLanguage();
  const districtName = useDistrictName();
  return (
    <article className="relative flex flex-col overflow-hidden rounded-2xl border bg-card">
      <Link to={`/listing/${listing.id}`} className="flex flex-1 flex-col outline-offset-[-2px]">
        <Thumb url={listing.thumb_url} species={listing.species} className="aspect-4/3 w-full" />
        <div className="flex flex-1 flex-col gap-1.5 p-3">
          <p className="font-semibold text-primary">
            {formatMoney(listing.price, listing.currency, lang)}{" "}
            <span className="text-xs font-normal text-muted-foreground">
              {t("listing.perHead")}
            </span>
          </p>
          <h3 className="line-clamp-2 leading-snug font-medium">{listing.title}</h3>
          <p className="flex items-center gap-1 text-xs text-muted-foreground">
            <MapPin aria-hidden className="size-3.5 shrink-0" />
            {districtName(listing.district)}, {t(`region.${listing.region}`)}
          </p>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
            <span>{t("listing.available", { count: listing.quantity_available })}</span>
            {listing.delivery_available && (
              <span className="inline-flex items-center gap-1">
                <Truck aria-hidden className="size-3.5" />
                <span className="sr-only">{t("listing.delivery")}</span>
              </span>
            )}
          </p>
          <div className="mt-auto pt-1">
            <SellerVerificationBadge listing={listing} />
          </div>
        </div>
      </Link>
      <div className="pointer-events-none absolute top-2 left-2 flex flex-col items-start gap-1">
        {listing.status !== "published" && (
          <StatusBadge status={listing.status} label={t(`listingStatus.${listing.status}`)} />
        )}
        {listing.featured && (
          <span className="inline-flex items-center gap-1 rounded-full bg-primary px-2.5 py-1 text-xs font-medium text-primary-foreground">
            <Sparkles aria-hidden className="size-3" />
            {t("listing.featured")}
          </span>
        )}
      </div>
      <FavoriteButton listing={listing} className="absolute top-2 right-2" />
    </article>
  );
}
