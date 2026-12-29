import { useQuery } from "@tanstack/react-query";
import { MessageSquareText } from "lucide-react";

import { api } from "@/api/client";
import { EmptyState } from "@/components/EmptyState";
import { Modal } from "@/components/Modal";
import { QueryView } from "@/components/QueryView";
import { StarRating } from "@/components/Stars";
import { useLanguage } from "@/i18n/useLanguage";
import { formatDate, formatNumber } from "@/lib/format";

const PARTS = ["accuracy", "condition", "communication", "reliability", "delivery"] as const;

export function ReviewsModal({ userId, onClose }: { userId: string; onClose: () => void }) {
  const { t, lang } = useLanguage();
  const reviews = useQuery({
    queryKey: ["reviews", userId],
    queryFn: ({ signal }) =>
      api.get("/api/v1/users/{user_id}/reviews", {
        path: { user_id: userId },
        signal,
      }),
  });
  return (
    <Modal
      open
      title={t("listing.reviews")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <QueryView query={reviews}>
        {(data) =>
          data.rating_count === 0 ? (
            <EmptyState icon={MessageSquareText} heading="h2" title={t("listing.noReviews")} />
          ) : (
            <>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                {PARTS.map((part) => {
                  const score = data.subratings[part];
                  return (
                    score && (
                      <div key={part} className="flex justify-between gap-2">
                        <dt className="text-muted-foreground">{t(`review.${part}`)}</dt>
                        <dd className="font-medium">{formatNumber(score, lang)}</dd>
                      </div>
                    )
                  );
                })}
              </dl>
              <ul className="mt-4 divide-y">
                {data.recent.map((review) => (
                  <li key={review.id} className="py-3">
                    <div className="flex items-center justify-between gap-2">
                      <StarRating value={review.rating} />
                      <time dateTime={review.created_at} className="text-xs text-muted-foreground">
                        {formatDate(review.created_at, lang)}
                      </time>
                    </div>
                    {review.comment && <p className="selectable mt-1">{review.comment}</p>}
                    <p className="mt-1 text-xs text-muted-foreground">
                      {review.reviewer_name}, {review.listing_title}
                    </p>
                  </li>
                ))}
              </ul>
            </>
          )
        }
      </QueryView>
    </Modal>
  );
}
