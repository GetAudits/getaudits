import { Button, Dialog, TextField } from "@getaudits/ui-kit";
import { useState } from "react";

type Props = {
  title: string;
  secret: string;
  /** What happened, for example that the old secret keeps working for 24 hours. */
  note?: string;
  onClose: () => void;
};

/**
 * The whole key, shown once after create or rotate (FR-011-01, AC-011-09). Nothing keeps it:
 * closing the dialog drops it, and the server stores only its hash.
 */
export function SecretDialog({ title, secret, note, onClose }: Props) {
  const [copied, setCopied] = useState<"" | "yes" | "no">("");

  async function copy() {
    try {
      await navigator.clipboard.writeText(secret);
      setCopied("yes");
    } catch {
      setCopied("no");
    }
  }

  return (
    <Dialog
      open
      title={title}
      onClose={onClose}
      size="md"
      footer={
        <>
          <Button onClick={() => void copy()}>Copy key</Button>
          <Button variant="primary" onClick={onClose}>
            I have saved the key
          </Button>
        </>
      }
    >
      <p>
        <strong>Copy this key now. It will not be shown again.</strong> Store it in your integration&apos;s secret
        store; anyone with it can use the API as this key.
      </p>
      {note ? <p>{note}</p> : null}
      <TextField label="API key" value={secret} readOnly onFocus={(e) => e.currentTarget.select()} />
      <p role="status" aria-live="polite">
        {copied === "yes" ? "Key copied." : copied === "no" ? "Could not copy; select the key and copy it yourself." : ""}
      </p>
    </Dialog>
  );
}
