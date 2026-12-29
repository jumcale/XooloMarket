import { Pencil, PlusCircle, Store } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api, type Schemas } from "@/api/client";
import { useMyListings } from "@/api/listings";
import { useAction } from "@/api/useAction";
import { ActionButtons } from "@/components/ActionButtons";
import { ConfirmModal } from "@/components/ConfirmModal";
import { EmptyState } from "@/components/EmptyState";
import { ListingLine } from "@/components/ListingLine";
import { QueryView } from "@/components/QueryView";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/i18n/useLanguage";
import { LISTING_ACTIONS, type ListingAction } from "@/lib/actions";
import { formatMoney } from "@/lib/format";

const EDITABLE = new Set(["draft", "pending_review", "published", "reserved", "expired"]);

function MyListingRow({ listing }: { listing: Schemas["MyListing"] }) {
  const { t, lang } = useLanguage();
  const [asking, setAsking] = useState<ListingAction | null>(null);
  const act = useAction(
    (action: ListingAction) =>
      api.post("/api/v1/listings/{listing_id}/status", {
        path: { listing_id: listing.id },
        body: { action },
      }),
    {
      success: "common.done",
      onSuccess: () => {
        setAsking(null);
      },
    },
  );
  return (
    <li className="space-y-3 rounded-2xl border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <ListingLine listing={listing}>
          <p>
            {formatMoney(listing.price, listing.currency, lang)}
            {", "}
            {t("listing.available", { count: listing.quantity_available })}
          </p>
          <p>{t("listing.views", { count: listing.views_count })}</p>
        </ListingLine>
        <StatusBadge status={listing.status} label={t(`listingStatus.${listing.status}`)} />
      </div>
      <div className="flex flex-wrap gap-2 empty:hidden">
        {EDITABLE.has(listing.status) && (
          <Button asChild variant="outline">
            <Link to={`/sell/${listing.id}/edit`}>
              <Pencil aria-hidden />
              {t("common.edit")}
            </Link>
          </Button>
        )}
        <ActionButtons
          table={LISTING_ACTIONS}
          allowed={listing.allowed_status_actions}
          label={(action) => t(`listingAction.${action}`)}
          busy={act.isPending}
          onAction={(action) => {
            if (LISTING_ACTIONS[action].ask) setAsking(action);
            else act.mutate(action);
          }}
        />
      </div>
      {asking && (
        <ConfirmModal
          open
          title={t(`listingAction.${asking}`)}
          body={t("listingAction.offersWarning")}
          confirmLabel={t(`listingAction.${asking}`)}
          busy={act.isPending}
          onClose={() => {
            setAsking(null);
          }}
          onConfirm={() => {
            act.mutate(asking);
          }}
        />
      )}
    </li>
  );
}

export function MyListings() {
  const { t } = useLanguage();
  const listings = useMyListings();
  return (
    <QueryView query={listings}>
      {(list) =>
        list.length === 0 ? (
          <EmptyState
            icon={Store}
            heading="h2"
            title={t("dash.noListings.title")}
            description={t("dash.noListings.body")}
            action={
              <Button asChild>
                <Link to="/sell">
                  <PlusCircle aria-hidden />
                  {t("home.sellCta.action")}
                </Link>
              </Button>
            }
          />
        ) : (
          <ul className="space-y-3">
            {list.map((listing) => (
              <MyListingRow key={listing.id} listing={listing} />
            ))}
          </ul>
        )
      }
    </QueryView>
  );
}
