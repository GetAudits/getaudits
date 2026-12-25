import { Button, FormErrors, TextArea } from "@getaudits/ui-kit";
import { useState, type FormEvent, type ReactNode } from "react";
import type { HelpMessageOut } from "../api/generated/types.gen";
import { problemOf } from "../api/errors";
import { When } from "./words";

export type ThreadItem = Pick<HelpMessageOut, "id" | "author" | "body" | "at"> & { fromStaff?: boolean; internal?: boolean };

/** The conversation, oldest first. A staff-only note says so in words. */
export function Thread({ items }: { items: ThreadItem[] }) {
  return (
    <ol className="sp-thread" aria-label="Messages">
      {items.map((m) => (
        <li key={m.id} data-internal={m.internal || undefined}>
          <p className="sp-thread__who">
            <strong>{m.author}</strong>
            {m.internal ? " (staff only)" : m.fromStaff ? " from GetAudits" : ""} <When value={m.at} />
          </p>
          <p className="sp-thread__text">{m.body}</p>
        </li>
      ))}
    </ol>
  );
}

/** One box to write in. The text stays if it could not be sent. */
export function Compose({ label, hint, send, onSend, extra }: { label: string; hint?: string; send: string; onSend: (text: string) => Promise<unknown>; extra?: ReactNode }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setMissing(!text.trim());
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await onSend(text.trim());
      setText("");
    } catch (err) {
      setError(problemOf(err).message);
    }
    setBusy(false);
  }
  return (
    <form className="sp-compose" onSubmit={submit} noValidate>
      <FormErrors errors={error ? [{ message: error }] : []} />
      <TextArea label={label} hint={hint} rows={5} maxLength={5000} value={text} error={missing ? "Write something first." : undefined} onChange={(e) => setText(e.target.value)} />
      <div className="sp-actions">
        <Button variant="primary" type="submit" disabled={busy}>
          {send}
        </Button>
        {extra}
      </div>
    </form>
  );
}
