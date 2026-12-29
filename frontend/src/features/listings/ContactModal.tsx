import { useQuery } from "@tanstack/react-query";
import { Lock, MessageCircle, Phone } from "lucide-react";

import { api, ApiError } from "@/api/client";
import { EmptyState } from "@/components/EmptyState";
import { Modal } from "@/components/Modal";
import { QueryView } from "@/components/QueryView";
import { ListSkeleton } from "@/components/Skeleton";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/i18n/useLanguage";

interface ContactModalProps {
  listingId: string;
  onClose: () => void;
}

/** The server decides who may see this (CLAUDE.md rule 5); a refusal explains how to unlock it. */
export function ContactModal({ listingId, onClose }: ContactModalProps) {
  const { t } = useLanguage();
  const contact = useQuery({
    queryKey: ["contact", listingId],
    queryFn: ({ signal }) =>
      api.get("/api/v1/listings/{listing_id}/contact", {
        path: { listing_id: listingId },
        signal,
      }),
    gcTime: 0, // private: don't keep it around after the sheet closes
  });
  const locked = contact.error instanceof ApiError && contact.error.code === "contact_locked";
  return (
    <Modal
      open
      title={t("listing.contactTitle")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      {locked ? (
        <EmptyState icon={Lock} heading="h2" title={t("listing.contactLocked")} />
      ) : (
        <QueryView query={contact} skeleton={<ListSkeleton rows={1} />}>
          {({ phone, exact_location, whatsapp_url }) => (
            <div className="space-y-4">
              <div>
                <p className="text-sm text-muted-foreground">{t("listing.phone")}</p>
                <p className="selectable text-lg font-semibold">+{phone}</p>
              </div>
              {exact_location && (
                <div>
                  <p className="text-sm text-muted-foreground">{t("listing.exactLocation")}</p>
                  <p className="selectable">{exact_location}</p>
                </div>
              )}
              <div className="grid grid-cols-2 gap-2">
                <Button asChild variant="outline">
                  <a href={`tel:+${phone}`}>
                    <Phone aria-hidden />
                    {t("listing.call")}
                  </a>
                </Button>
                <Button asChild>
                  <a href={whatsapp_url} target="_blank" rel="noopener noreferrer">
                    <MessageCircle aria-hidden />
                    WhatsApp
                    <span className="sr-only">: {t("listing.whatsapp")}</span>
                  </a>
                </Button>
              </div>
            </div>
          )}
        </QueryView>
      )}
    </Modal>
  );
}
