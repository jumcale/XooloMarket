import { useState } from "react";

import { api, type Schemas } from "@/api/client";
import { useAction } from "@/api/useAction";
import { Modal } from "@/components/Modal";
import { Button } from "@/components/ui/button";
import { Field, Select, Textarea } from "@/components/ui/field";
import { useLanguage } from "@/i18n/useLanguage";
import { asOneOf } from "@/lib/marketplace";

type Reason = Schemas["ReportCreate"]["reason"];
const REASONS: Reason[] = [
  "misleading",
  "fraud",
  "animal_welfare",
  "prohibited",
  "spam",
  "abuse",
  "other",
];

interface ReportModalProps {
  target: Pick<Schemas["ReportCreate"], "target_type" | "target_id">;
  onClose: () => void;
}

export function ReportModal({ target, onClose }: ReportModalProps) {
  const { t } = useLanguage();
  const [reason, setReason] = useState<Reason>("misleading");
  const [details, setDetails] = useState("");
  const send = useAction((body: Schemas["ReportCreate"]) => api.post("/api/v1/reports", { body }), {
    success: "report.sent",
    onSuccess: onClose,
  });
  return (
    <Modal
      open
      title={t("report.title")}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          send.mutate({ ...target, reason, details: details.trim() || null });
        }}
      >
        <Field id="report-reason" label={t("report.reason")}>
          {(control) => (
            <Select
              {...control}
              value={reason}
              onChange={(event) => {
                setReason(asOneOf(REASONS, event.target.value) ?? "other");
              }}
            >
              {REASONS.map((r) => (
                <option key={r} value={r}>
                  {t(`report.reason.${r}`)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field id="report-details" label={`${t("report.details")} ${t("common.optional")}`}>
          {(control) => (
            <Textarea
              {...control}
              rows={4}
              maxLength={2000}
              value={details}
              onChange={(event) => {
                setDetails(event.target.value);
              }}
            />
          )}
        </Field>
        <Button type="submit" className="w-full" disabled={send.isPending}>
          {t(send.isPending ? "common.sending" : "report.submit")}
        </Button>
      </form>
    </Modal>
  );
}
