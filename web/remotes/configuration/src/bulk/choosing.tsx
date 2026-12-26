import { Button, Checkbox } from "@getaudits/ui-kit";
import { useState, type ReactNode } from "react";
import { counted, MOST, type BulkChangeOut } from "./bulkApi";
import "./bulk.css";

export type Choice = {
  ids: ReadonlySet<string>;
  /** Everything the list's filters match, on every page. */
  all: boolean;
  has: (id: string) => boolean;
  toggle: (id: string, on: boolean) => void;
  togglePage: (on: boolean) => void;
  chooseAll: () => void;
  clear: () => void;
};

/**
 * The records ticked in a list (FR-032-01). Ticks stay while the person searches and pages, so
 * they can gather records; "everything that matches" ends when `filters` (the search as text)
 * change, since it would then mean other records.
 */
export function useChoice(filters: string, page: string[]): Choice {
  const [ids, setIds] = useState<ReadonlySet<string>>(new Set());
  const [allOf, setAllOf] = useState<string | null>(null);
  const all = allOf === filters;
  const from = (on: boolean, change: string[]) => {
    const next = new Set(all ? page : ids);
    for (const id of change) {
      if (on) next.add(id);
      else next.delete(id);
    }
    setIds(next);
    setAllOf(null);
  };
  return {
    ids,
    all,
    has: (id) => all || ids.has(id),
    toggle: (id, on) => from(on, [id]),
    togglePage: (on) => from(on, page),
    chooseAll: () => {
      setIds(new Set());
      setAllOf(filters);
    },
    clear: () => {
      setIds(new Set());
      setAllOf(null);
    },
  };
}

/** The first cell of a row that can be ticked: the box, then what the cell showed before. */
export function Pick({ choice, id, name, children }: { choice: Choice; id: string; name: string; children: ReactNode }) {
  return (
    <div className="ga-pick">
      <input
        type="checkbox"
        aria-label={`Choose ${name}`}
        checked={choice.has(id)}
        onChange={(e) => choice.toggle(id, e.target.checked)}
      />
      <div>{children}</div>
    </div>
  );
}

type BarProps = {
  choice: Choice;
  kind: BulkChangeOut["kind"];
  /** Ids on this page. */
  page: string[];
  /** How many records the filters match. */
  total: number;
  onChange: () => void;
};

/** Ticks the page, offers everything that matches, and starts the change. */
export function ChoiceBar({ choice, kind, page, total, onChange }: BarProps) {
  if (page.length === 0 && choice.ids.size === 0) return null;
  const count = choice.all ? total : choice.ids.size;
  const wholePage = page.length > 0 && page.every((id) => choice.has(id));
  const more = wholePage && !choice.all && total > page.length;
  return (
    <div className="ga-choice" role="group" aria-label="Change many at once">
      <Checkbox label="Choose this page" checked={wholePage} onChange={(e) => choice.togglePage(e.target.checked)} />
      {count > 0 ? (
        <>
          <strong role="status">{`${counted(kind, count)} chosen`}</strong>
          {more && total <= MOST ? (
            <Button size="sm" variant="ghost" onClick={choice.chooseAll}>
              {`Choose all ${total} that match`}
            </Button>
          ) : null}
          <Button size="sm" variant="primary" disabled={count > MOST} onClick={onChange}>
            Change
          </Button>
          <Button size="sm" variant="ghost" onClick={choice.clear}>
            Clear choice
          </Button>
          {count > MOST || (more && total > MOST) ? (
            <p className="ga-hint">{`One change covers up to ${MOST}. Use the filters to narrow the list.`}</p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
