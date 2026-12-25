import { Button } from "@getaudits/ui-kit";
import { useState } from "react";
import type { Announcement } from "../session/me";
import { readPrefs, writePrefs } from "../session/prefs";

/** As many as a person could have closed and still be shown. */
const KEPT = 20;

/**
 * Messages from GetAudits (027 FR-027-12). Closing one is remembered for this person on this
 * device; a problem or planned work can be closed too, because it stays true once read.
 */
export function News({ items = [], userId }: { items?: Announcement[]; userId: string }) {
  const [closed, setClosed] = useState(() => readPrefs(userId).closedNews ?? []);
  const showing = items.filter((a) => !closed.includes(a.id));
  if (!showing.length) return null;
  function close(id: string) {
    const next = [...closed, id].slice(-KEPT);
    setClosed(next);
    writePrefs(userId, { closedNews: next });
  }
  return (
    <section className="ga-broadcasts" aria-label="From GetAudits">
      {showing.map((a) => (
        <div key={a.id} className="ga-broadcast" role="status">
          <p className="ga-broadcast__message">
            <strong>{a.title}</strong> {a.body}
          </p>
          <Button size="sm" aria-label={`Close: ${a.title}`} onClick={() => close(a.id)}>
            Close
          </Button>
        </div>
      ))}
    </section>
  );
}
