import { FlaskConical } from "lucide-react";

import { Modal } from "@/components/Modal";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/i18n/useLanguage";

interface PayModalProps {
  amount: string;
  processing: boolean;
  onPay: () => void;
  onClose: () => void;
}

export function PayModal({ amount, processing, onPay, onClose }: PayModalProps) {
  const { t } = useLanguage();
  return (
    <Modal
      open
      title={t("pay.title", { amount })}
      onOpenChange={(open) => {
        if (!open && !processing) onClose();
      }}
    >
      <p className="flex gap-3 rounded-xl bg-muted p-3">
        <FlaskConical aria-hidden className="mt-0.5 size-5 shrink-0" />
        {t("pay.body")}
      </p>
      <Button size="lg" className="mt-5 w-full" disabled={processing} onClick={onPay}>
        <span aria-live="polite">{t(processing ? "pay.processing" : "pay.confirm")}</span>
      </Button>
    </Modal>
  );
}
