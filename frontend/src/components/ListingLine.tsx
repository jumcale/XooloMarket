import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { Schemas } from "@/api/client";
import { Thumb } from "@/features/listings/ListingCard";

/** Small photo, title link and a line below: the top of offer and order cards. */
export function ListingLine({
  listing,
  children,
}: {
  listing: Schemas["ListingRef"];
  children: ReactNode;
}) {
  return (
    <div className="flex min-w-0 flex-1 basis-56 gap-3">
      <Thumb
        url={listing.thumb_url}
        species={listing.species}
        className="size-16 shrink-0 rounded-xl text-2xl"
      />
      <div className="min-w-0">
        <Link
          to={`/listing/${listing.id}`}
          className="font-semibold break-words underline-offset-4 hover:underline"
        >
          {listing.title}
        </Link>
        <div className="mt-0.5 text-sm text-muted-foreground">{children}</div>
      </div>
    </div>
  );
}
