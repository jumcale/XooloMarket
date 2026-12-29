import { useState } from "react";

import type { Schemas } from "@/api/client";
import { Modal } from "@/components/Modal";
import { StarInput } from "@/components/Stars";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/field";
import { useLanguage } from "@/i18n/useLanguage";

const PARTS = ["accuracy", "condition", "communication", "reliability", "delivery"] as const;

interface ReviewModalProps {
  /** Only ask about transport when there was some. */
  hadTransport: boolean;
  busy: boolean;
  onSubmit: (review: Schemas["ReviewIn"] | null) => void;
  onClose: () => void;
}

export function ReviewModal({ hadTransport, busy, onSubmit, onClose }: ReviewModalProps) {
  const { t } = useLanguage();
  const [rating, setRating] = useState(0);
  const [parts, setParts] = useState<Partial<Record<(typeof PARTS)[number], number>>>({});
  const [comment, setComment] = useState("");
  const [missing, setMissing] = useState(false);
  return (
    <Modal
      open
      title={t("review.title")}
      description={t("review.body")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          setMissing(rating === 0);
          if (rating > 0) onSubmit({ rating, ...parts, comment: comment.trim() || null });
        }}
      >
        <StarInput name="rating" label={t("review.rating")} value={rating} onChange={setRating} />
        {missing && (
          <p role="alert" className="text-sm text-destructive">
            {t("review.pick")}
          </p>
        )}
        <div className="my-3 border-t pt-2">
          {PARTS.filter((part) => part !== "delivery" || hadTransport).map((part) => (
            <StarInput
              key={part}
              name={part}
              label={t(`review.${part}`)}
              value={parts[part] ?? 0}
              onChange={(value) => {
                setParts({ ...parts, [part]: value });
              }}
            />
          ))}
        </div>
        <Field id="review-comment" label={`${t("review.comment")} ${t("common.optional")}`}>
          {(control) => (
            <Textarea
              {...control}
              rows={3}
              maxLength={1000}
              value={comment}
              onChange={(event) => {
                setComment(event.target.value);
              }}
            />
          )}
        </Field>
        <div className="mt-5 grid gap-2">
          <Button type="submit" size="lg" disabled={busy}>
            {t(busy ? "common.sending" : "review.submit")}
          </Button>
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            onClick={() => {
              onSubmit(null);
            }}
          >
            {t("review.skip")}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
