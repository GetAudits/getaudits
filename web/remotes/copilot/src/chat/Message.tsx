import { Button } from "@getaudits/ui-kit";
import { Link } from "react-router";
import type { ChatDraft, Figure } from "../api/generated/copilot/types.gen";

export type Turn = {
  id: string;
  role: "user" | "assistant";
  text: string;
  status?: "answered" | "refused" | "failed";
  figures?: Figure[];
  figuresNote?: string | null;
  drafts?: ChatDraft[];
  label?: string | null;
};

function plural(n: number, one: string): string {
  return `${n} ${one}${n === 1 ? "" : "s"}`;
}

/** One question or answer. An answer ends with its figures, each a link to the page with the same
 * filters (FR-010-11), its draft cards (FR-010-13) and the AI draft label (FR-010-16). */
export function Message({ turn, onOpenDraft }: { turn: Turn; onOpenDraft: (draft: ChatDraft) => void }) {
  if (turn.role === "user") {
    return (
      <li className="ga-copilot-turn ga-copilot-turn--question">
        <p className="ga-copilot-turn__who">You asked</p>
        <p className="ga-copilot-turn__text">{turn.text}</p>
      </li>
    );
  }
  const figures = turn.figures ?? [];
  return (
    <li className="ga-copilot-turn ga-copilot-turn--answer">
      <p className="ga-copilot-turn__who">Copilot</p>
      <p className="ga-copilot-turn__text">{turn.text}</p>
      {(turn.drafts ?? []).map((draft, i) => (
        <section key={i} className="ga-copilot-card" aria-label={`Draft checklist: ${draft.name}`}>
          <p className="ga-copilot-card__name">{draft.name}</p>
          <p className="ga-copilot-card__meta">
            Draft checklist, {plural(draft.questionCount, "question")} in {plural(draft.sectionCount, "section")}
          </p>
          <Button variant="primary" size="sm" onClick={() => onOpenDraft(draft)}>
            Open as draft
          </Button>
        </section>
      ))}
      {figures.length > 0 ? (
        <div className="ga-copilot-figures">
          <p className="ga-copilot-figures__title">Figures used</p>
          <ul>
            {figures.map((f) => (
              <li key={f.link}>
                <Link to={f.link}>{f.label}</Link>
              </li>
            ))}
          </ul>
        </div>
      ) : turn.figuresNote ? (
        <p className="ga-copilot-figures__none">{turn.figuresNote}</p>
      ) : null}
      {turn.label ? <p className="ga-copilot-label">{turn.label}</p> : null}
    </li>
  );
}
