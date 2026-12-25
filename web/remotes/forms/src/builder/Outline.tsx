import { Button, SidePanel } from "@getaudits/ui-kit";
import { ReorderList } from "@getaudits/ui-parts/reorder";
import { countQuestions, type Page } from "./model";

type Props = {
  pages: Page[];
  selectedId: string;
  onSelect: (pageId: string) => void;
  /** Matching question ids while a search or filter is on. */
  matches: Set<string> | null;
  editable: boolean;
  onMove: (from: number, to: number) => void;
  onAdd: () => void;
  /** Open as a sheet on a phone (018 FR-018-14); `onClose` then shows its close button. */
  open?: boolean;
  onClose?: () => void;
};

function countMatches(page: Page, matches: Set<string>): number {
  let n = 0;
  for (const s of page.sections ?? []) {
    for (const q of s.questions ?? []) if (matches.has(q.id)) n += 1;
    for (const sub of s.subsections ?? []) for (const q of sub.questions ?? []) if (matches.has(q.id)) n += 1;
  }
  return n;
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** Pages with their question counts (FR-003-10); while filtering, the matches on each page. */
export function Outline({ pages, selectedId, onSelect, matches, editable, onMove, onAdd, open = false, onClose }: Props) {
  return (
    <SidePanel title="Outline" side="start" className={open ? "ga-builder__outline is-open" : "ga-builder__outline"} onClose={open ? onClose : undefined} modal={open}>
      <ReorderList
        label="Pages"
        items={pages}
        getKey={(p) => p.id}
        getLabel={(p) => p.title?.trim() || "Untitled page"}
        onMove={onMove}
        disabled={!editable || matches !== null}
        renderItem={(page) => {
          const title = page.title?.trim() || "Untitled page";
          const count = matches
            ? plural(countMatches(page, matches), "match", "matches")
            : plural(countQuestions(page), "question", "questions");
          return (
            <button
              type="button"
              className="ga-builder__page-link"
              aria-current={page.id === selectedId ? "true" : undefined}
              onClick={() => onSelect(page.id)}
            >
              {`${title}, ${count}`}
            </button>
          );
        }}
      />
      {editable && (
        <div className="ga-builder__panel-actions">
          <Button size="sm" onClick={onAdd}>
            Add page
          </Button>
        </div>
      )}
    </SidePanel>
  );
}
