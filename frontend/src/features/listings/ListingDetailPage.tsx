import { BadgeCheck, Flag, Pencil, PlayCircle, Truck } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api, ApiError } from "@/api/client";
import { useListing, type ListingDetailData } from "@/api/listings";
import { NotFoundPage } from "@/components/NotFoundPage";
import { Card, Facts } from "@/components/Page";
import { QueryView } from "@/components/QueryView";
import { ListSkeleton } from "@/components/Skeleton";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { ContactModal } from "@/features/listings/ContactModal";
import { Gallery } from "@/features/listings/Gallery";
import { FavoriteButton } from "@/features/listings/ListingCard";
import { MakeOfferModal } from "@/features/listings/MakeOfferModal";
import { ReportModal } from "@/features/listings/ReportModal";
import { ReviewsModal } from "@/features/listings/ReviewsModal";
import { VerificationDetails } from "@/features/listings/SellerVerificationBadge";
import { useDistrictName } from "@/features/listings/useDistrictName";
import { useLanguage } from "@/i18n/useLanguage";
import { formatDate, formatMoney, formatNumber } from "@/lib/format";
import { SPECIES_EMOJI } from "@/lib/marketplace";
import { useRequireAuthAction } from "@/routes/useRequireAuthAction";

const PUBLIC = new Set(["published", "reserved", "sold"]);

/** Counted once per visitor every 6 hours by the server. Failure doesn't matter to anyone. */
function useViewPing(listing: ListingDetailData) {
  const { id, status, is_owner } = listing;
  useEffect(() => {
    if (is_owner || !PUBLIC.has(status)) return;
    api
      .post("/api/v1/listings/{listing_id}/view", { path: { listing_id: id } })
      .catch(() => undefined);
  }, [id, status, is_owner]);
}

function Detail({ listing }: { listing: ListingDetailData }) {
  const { t, lang } = useLanguage();
  const navigate = useNavigate();
  const requireAuth = useRequireAuthAction();
  const districtName = useDistrictName();
  const [sheet, setSheet] = useState<"offer" | "contact" | "report" | "reviews" | null>(null);
  useViewPing(listing);
  const close = () => {
    setSheet(null);
  };
  const { seller } = listing;
  const canOffer = listing.status === "published" && listing.quantity_available > 0;
  const editable = !["suspended", "rejected", "sold"].includes(listing.status);

  return (
    <div className="mx-auto grid max-w-7xl gap-5 px-4 py-5 lg:grid-cols-[3fr_2fr] lg:items-start lg:py-8">
      <Gallery key={listing.id} listing={listing} />

      <div className="space-y-5 lg:sticky lg:top-24 lg:row-span-2">
        <Card>
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-sm text-muted-foreground">
                <span aria-hidden>{SPECIES_EMOJI[listing.species]} </span>
                {t(`species.${listing.species}`)}
              </p>
              <h1 className="mt-1 text-2xl font-semibold text-balance">{listing.title}</h1>
            </div>
            {!listing.is_owner && <FavoriteButton listing={listing} className="shrink-0" />}
          </div>
          <p className="mt-3 text-2xl font-bold text-primary">
            {formatMoney(listing.price, listing.currency, lang)}{" "}
            <span className="text-sm font-normal text-muted-foreground">
              {t("listing.perHead")}
            </span>
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <span>{t(`priceType.${listing.price_type}`)}</span>
            {(listing.is_owner || listing.status !== "published") && (
              <StatusBadge status={listing.status} label={t(`listingStatus.${listing.status}`)} />
            )}
          </div>
          <p className="mt-1 text-sm">
            {t("listing.available", { count: listing.quantity_available })}
          </p>
          <div className="mt-5 grid gap-2">
            {listing.is_owner ? (
              editable && (
                <Button asChild size="lg">
                  <Link to={`/sell/${listing.id}/edit`}>
                    <Pencil aria-hidden />
                    {t("listing.editOwn")}
                  </Link>
                </Button>
              )
            ) : (
              <>
                {canOffer ? (
                  <Button
                    size="lg"
                    onClick={requireAuth(() => {
                      setSheet("offer");
                    })}
                  >
                    {t("listing.makeOffer")}
                  </Button>
                ) : (
                  <p className="rounded-xl bg-muted px-3 py-3 text-sm">
                    {t("listing.unavailable")}
                  </p>
                )}
                <Button
                  variant="outline"
                  onClick={requireAuth(() => {
                    setSheet("contact");
                  })}
                >
                  {t("listing.contact")}
                </Button>
              </>
            )}
          </div>
        </Card>

        <Card aria-labelledby="seller">
          <h2 id="seller" className="section-label">
            {t("listing.seller")}
          </h2>
          <p className="mt-2 text-lg font-semibold">{seller.full_name}</p>
          <p className="text-sm text-muted-foreground">{t(`sellerType.${listing.seller_type}`)}</p>
          {seller.rating_count > 0 && seller.rating_avg ? (
            <button
              type="button"
              className="mt-1 min-h-11 text-left text-sm font-medium text-primary underline underline-offset-4"
              onClick={() => {
                setSheet("reviews");
              }}
            >
              {t("listing.ratingLine", {
                avg: formatNumber(seller.rating_avg, lang),
                count: seller.rating_count,
              })}
            </button>
          ) : (
            <p className="mt-2 text-sm text-muted-foreground">{t("listing.noReviews")}</p>
          )}
        </Card>

        <div className="flex flex-wrap gap-2">
          <Button asChild variant="ghost" size="sm">
            <Link to={`/transport?region=${listing.region}`}>
              <Truck aria-hidden />
              {t("listing.transport")}
            </Link>
          </Button>
          {!listing.is_owner && (
            <Button
              variant="ghost"
              size="sm"
              onClick={requireAuth(() => {
                setSheet("report");
              })}
            >
              <Flag aria-hidden />
              {t("listing.report")}
            </Button>
          )}
        </div>
      </div>

      <div className="space-y-5">
        <Card aria-labelledby="about">
          <h2 id="about" className="mb-3 font-semibold">
            {t("listing.about")}
          </h2>
          <Facts
            items={[
              [t("listing.breed"), listing.breed ?? t("common.unknown")],
              [t("listing.sex"), t(`sex.${listing.sex}`)],
              [
                t("listing.age"),
                listing.age_years
                  ? t("common.years", {
                      count: formatNumber(listing.age_years, lang),
                    })
                  : t("common.unknown"),
              ],
              [
                t("listing.weight"),
                listing.weight_kg
                  ? t("common.kg", {
                      count: formatNumber(listing.weight_kg, lang),
                    })
                  : t("common.unknown"),
              ],
              [t("listing.color"), listing.color ?? t("common.unknown")],
              [t("listing.purpose"), t(`purpose.${listing.purpose}`)],
              [
                t("listing.location"),
                `${listing.public_location ?? districtName(listing.district)}, ${t(`region.${listing.region}`)}`,
              ],
              [t("listing.id"), listing.marketplace_id],
              [t("listing.delivery"), t(listing.delivery_available ? "common.yes" : "common.no")],
            ]}
          />
          <h3 className="mt-5 mb-1 font-semibold">{t("listing.description")}</h3>
          <p className="selectable break-words whitespace-pre-line">
            {listing.description || t("listing.noDescription")}
          </p>
          {listing.video_url && (
            <a
              href={listing.video_url}
              target="_blank"
              rel="noopener noreferrer nofollow"
              className="mt-3 inline-flex min-h-11 items-center gap-2 font-medium text-primary underline underline-offset-4"
            >
              <PlayCircle aria-hidden className="size-5" />
              {t("listing.video")}
            </a>
          )}
          <p className="mt-3 text-xs text-muted-foreground">
            {t("listing.views", { count: listing.views_count })}
          </p>
        </Card>

        <Card aria-labelledby="health">
          <h2 id="health" className="mb-3 flex items-center gap-2 font-semibold">
            <BadgeCheck aria-hidden className="size-5 text-primary" />
            {t("listing.healthTitle")}
          </h2>
          <Facts items={[[t("listing.healthReported"), t(`health.${listing.health_status}`)]]} />
          <div className="mt-4 border-t pt-4">
            <VerificationDetails listing={listing} />
          </div>
        </Card>

        {listing.price_history.length > 1 && (
          <Card aria-labelledby="history">
            <h2 id="history" className="mb-2 font-semibold">
              {t("listing.priceHistory")}
            </h2>
            <ul className="divide-y">
              {listing.price_history.map((point, i) => (
                <li key={i} className="flex justify-between py-2 text-sm">
                  <time dateTime={point.created_at} className="text-muted-foreground">
                    {formatDate(point.created_at, lang)}
                  </time>
                  <span className="font-medium">
                    {formatMoney(point.price, listing.currency, lang)}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>

      {sheet === "offer" && (
        <MakeOfferModal
          listing={listing}
          onClose={close}
          onSent={() => {
            void navigate("/offers?tab=sent");
          }}
        />
      )}
      {sheet === "contact" && <ContactModal listingId={listing.id} onClose={close} />}
      {sheet === "report" && (
        <ReportModal target={{ target_type: "listing", target_id: listing.id }} onClose={close} />
      )}
      {sheet === "reviews" && <ReviewsModal userId={seller.id} onClose={close} />}
    </div>
  );
}

export function ListingDetailPage() {
  const { id = "" } = useParams();
  const listing = useListing(id);
  // 422: the address doesn't even contain a valid ID.
  if (listing.error instanceof ApiError && [404, 422].includes(listing.error.status)) {
    return <NotFoundPage />;
  }
  return (
    <QueryView
      query={listing}
      skeleton={
        <div className="mx-auto max-w-7xl px-4 py-6">
          <ListSkeleton />
        </div>
      }
    >
      {(data) => <Detail listing={data} />}
    </QueryView>
  );
}
