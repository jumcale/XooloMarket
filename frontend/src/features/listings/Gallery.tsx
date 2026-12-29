import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";

import type { ListingDetailData } from "@/api/listings";
import { Thumb } from "@/features/listings/ListingCard";
import { useLanguage } from "@/i18n/useLanguage";
import { cn } from "@/lib/utils";

const arrow =
  "absolute top-1/2 flex size-11 -translate-y-1/2 items-center justify-center rounded-full bg-black/60 text-white hover:bg-black/75";

export function Gallery({ listing }: { listing: ListingDetailData }) {
  const { t } = useLanguage();
  const [index, setIndex] = useState(0);
  const { photos } = listing;
  const total = photos.length;
  const photo = photos[index];
  if (!photo) {
    return (
      <div className="relative">
        <Thumb
          url={null}
          species={listing.species}
          className="aspect-4/3 w-full rounded-2xl text-7xl"
        />
        <p className="absolute inset-x-0 bottom-4 text-center text-sm text-muted-foreground">
          {t("listing.noPhoto")}
        </p>
      </div>
    );
  }
  const go = (step: number) => {
    setIndex((index + step + total) % total);
  };
  const counter = t("listing.photoCount", { n: index + 1, total });
  return (
    <div>
      <div className="relative overflow-hidden rounded-2xl border bg-muted">
        <img
          src={photo.url}
          alt={`${listing.title}. ${counter}`}
          width={photo.width}
          height={photo.height}
          className="aspect-4/3 w-full object-cover"
        />
        {total > 1 && (
          <>
            <button
              type="button"
              aria-label={t("listing.previousPhoto")}
              className={cn(arrow, "left-2")}
              onClick={() => {
                go(-1);
              }}
            >
              <ChevronLeft aria-hidden />
            </button>
            <button
              type="button"
              aria-label={t("listing.nextPhoto")}
              className={cn(arrow, "right-2")}
              onClick={() => {
                go(1);
              }}
            >
              <ChevronRight aria-hidden />
            </button>
            <span
              aria-live="polite"
              className="absolute right-3 bottom-3 rounded-full bg-black/60 px-3 py-1 text-xs text-white"
            >
              <span aria-hidden>
                {index + 1} / {total}
              </span>
              <span className="sr-only">{counter}</span>
            </span>
          </>
        )}
      </div>
      {total > 1 && (
        <ul className="mt-2 flex gap-2 overflow-x-auto p-1">
          {photos.map((p, i) => (
            <li key={p.storage_key} className="shrink-0">
              <button
                type="button"
                aria-label={t("listing.showPhoto", { n: i + 1 })}
                aria-current={i === index}
                onClick={() => {
                  setIndex(i);
                }}
                className={cn(
                  "block overflow-hidden rounded-lg border-2",
                  i === index ? "border-primary" : "border-transparent",
                )}
              >
                <img src={p.thumb_url} alt="" className="size-16 object-cover" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
