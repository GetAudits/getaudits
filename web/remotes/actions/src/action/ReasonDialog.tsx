import { Button, Dialog, TextArea } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";

export type ReasonDialogProps = {
  open: boolean;
  title: string;
  label: string;
  confirmLabel: string;
  /** Required reasons need `min` characters; an optional one may be left empty. */
  required?: boolean;
  min?: number;
  max: number;
  busy?: boolean;
  /** A server refusal to show under the field. */
  error?: string;
  tone?: "primary" | "danger";
  onSubmit: (reason: string) => void;
  onClose: () => void;
};

/** Asks for a reason before a move such as reject, reopen or archive (FR-006-10, 11, 15). */
export function ReasonDialog({
  open,
  title,
  label,
  confirmLabel,
  required = true,
  min = 3,
  max,
  busy = false,
  error,
  tone = "primary",
  onSubmit,
  onClose,
}: ReasonDialogProps) {
  const [text, setText] = useState("");
  const [problem, setProblem] = useState<string | undefined>();
  useEffect(() => {
    if (open) {
      setText("");
      setProblem(undefined);
    }
  }, [open]);

  const submit = () => {
    const reason = text.trim();
    if ((required || reason) && reason.length < min) {
      setProblem(`Write at least ${min} characters.`);
      return;
    }
    setProblem(undefined);
    onSubmit(reason);
  };

  return (
    <Dialog
      open={open}
      title={title}
      onClose={onClose}
      dismissDisabled={busy}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant={tone === "danger" ? "danger" : "primary"} onClick={submit} disabled={busy}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <TextArea
        label={label}
        required={required}
        maxLength={max}
        hint={`${required ? "" : "Optional. "}Up to ${max} characters.`}
        value={text}
        error={problem ?? error}
        onChange={(e) => setText(e.target.value)}
      />
    </Dialog>
  );
}
