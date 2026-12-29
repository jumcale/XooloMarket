import { useState } from "react";

import { Modal } from "@/components/Modal";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/field";
import { useLanguage } from "@/i18n/useLanguage";

interface ConfirmModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  body: string;
  confirmLabel: string;
  destructive?: boolean;
  busy?: boolean;
  /** Ask for a note; `required` keeps the button off until there is one. */
  note?: { label: string; required?: boolean };
  onConfirm: (note: string) => void;
}

export function ConfirmModal(props: ConfirmModalProps) {
  const { open, onClose, title, body, confirmLabel, destructive, busy = false, note } = props;
  const { t } = useLanguage();
  const [text, setText] = useState("");
  return (
    <Modal
      open={open}
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title={title}
      description={body}
    >
      {note && (
        <Field id="confirm-note" label={note.label}>
          {(control) => (
            <Textarea
              {...control}
              rows={3}
              maxLength={500}
              value={text}
              onChange={(event) => {
                setText(event.target.value);
              }}
            />
          )}
        </Field>
      )}
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          {t("common.back")}
        </Button>
        <Button
          variant={destructive ? "destructive" : "default"}
          disabled={busy || (note?.required === true && text.trim().length < 3)}
          onClick={() => {
            props.onConfirm(text.trim());
          }}
        >
          {confirmLabel}
        </Button>
      </div>
    </Modal>
  );
}
