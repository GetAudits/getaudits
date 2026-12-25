import { Button, SidePanel } from "@getaudits/ui-kit";
import { countQuestions, type Page, type Section } from "./model";

type Props = {
  pages: Page[];
  selectedId: string;
  /** The section in view, marked in the list. */
  sectionId: string | null;
  onSelect: (pageId: string, sectionId?: string) => void;
  /** Matching question ids while a search or filter is on. */
  matches: Set<string> | null;
  editable: boolean;
  onAdd: () => void;
  /** Open as a sheet on a phone (018 FR-018-14); `onClose` then shows its close button. */
  open?: boolean;
  onClose?: () => void;
};

const sectionIds = (s: Section) => [...(s.questions ?? []), ...(s.subsections ?? []).flatMap((sub) => sub.questions ?? [])].map((q) => q.id);

const unit = (n: number, matching: boolean) => (matching ? (n === 1 ? "match" : "matches") : n === 1 ? "question" : "questions");

/** One line of the outline: a name and its count, read out as "Floors, 4 questions". */
function Entry({ title, n, matching, className, current, onClick }: { title: string; n: number; matching: boolean; className: string; current: "true" | "location" | undefined; onClick: () => void }) {
  return (
    <button type="button" className={className} aria-current={current} onClick={onClick}>
      <span>{title}</span>
      <span className="ga-visually-hidden">,</span>{" "}
      <span className="ga-builder__outline-count">{n}</span>{" "}
      <span className="ga-visually-hidden">{unit(n, matching)}</span>
    </button>
  );
}

/** Pages and their sections with their question counts (FR-003-10, FR-029-09). */
export function Outline({ pages, selectedId, sectionId, onSelect, matches, editable, onAdd, open = false, onClose }: Props) {
  const matching = matches !== null;
  return (
    <SidePanel title="Outline" side="start" className={open ? "ga-builder__outline is-open" : "ga-builder__outline"} onClose={open ? onClose : undefined} modal={open}>
      <ul className="ga-builder__outline-list" aria-label="Pages">
        {pages.map((page) => {
          const sections = page.sections ?? [];
          const here = page.id === selectedId;
          return (
            <li key={page.id}>
              <Entry
                className="ga-builder__page-link"
                title={page.title?.trim() || "Untitled page"}
                n={matches ? sections.flatMap(sectionIds).filter((id) => matches.has(id)).length : countQuestions(page)}
                matching={matching}
                current={here ? "true" : undefined}
                onClick={() => onSelect(page.id)}
              />
              {sections.length > 0 && (
                <ul>
                  {sections.map((s) => {
                    const ids = sectionIds(s);
                    return (
                      <li key={s.id}>
                        <Entry
                          className="ga-builder__section-link"
                          title={s.title?.trim() || "Untitled section"}
                          n={matches ? ids.filter((id) => matches.has(id)).length : ids.length}
                          matching={matching}
                          current={here && s.id === sectionId ? "location" : undefined}
                          onClick={() => onSelect(page.id, s.id)}
                        />
                      </li>
                    );
                  })}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
      {editable && (
        <Button size="sm" variant="ghost" onClick={onAdd}>
          Add page
        </Button>
      )}
    </SidePanel>
  );
}
