import { Button, TextArea, TextField } from "@getaudits/ui-kit";
import { ReorderList } from "@getaudits/ui-parts/reorder";
import { useId, useState, type FormEvent } from "react";
import { TYPE_NAMES } from "../shared/ChecklistContent";
import { RowMenu } from "../shared/RowMenu";
import { allQuestions, isChoice, questionLabel, type Content, type Question, type Section, type Subsection } from "./model";

/** What the section and question views can ask the builder to do. */
export type SectionActions = {
  rename: (containerId: string, change: { title: string; help: string }) => void;
  addSubsection: (sectionId: string) => void;
  remove: (containerId: string) => void;
  moveSubsection: (sectionId: string, from: number, to: number) => void;
  moveQuestion: (containerId: string, from: number, to: number) => void;
  toggle: (containerId: string) => void;
  addQuestion: (containerId: string, title: string) => void;
  /** Bulk edit: questions show a checkbox while selecting (FR-003-18). */
  selecting: boolean;
  isSelected: (questionId: string) => boolean;
  toggleSelected: (questionId: string) => void;
  /** A tag's name for the chips on a question row (019 FR-019-07). */
  tagLabel: (tagId: string) => string;
  question: {
    edit: (questionId: string) => void;
    duplicate: (questionId: string) => void;
    moveTo: (questionId: string) => void;
    remove: (questionId: string) => void;
  };
};

type Props = {
  content: Content;
  container: Section | Subsection;
  /** Sections may hold one level of sub-sections. */
  level: "section" | "subsection";
  editable: boolean;
  /** Reordering is off while a search or filter is on. */
  reorderable: boolean;
  collapsed: Set<string>;
  matches: Set<string> | null;
  actions: SectionActions;
};

const OPS: Record<string, string> = { eq: "is", gt: "is more than", lt: "is less than" };

/** Plain-English description of a question's condition, for example: Shows when "Clean?" is No. */
export function conditionText(content: Content, q: Question): string | null {
  const cond = q.condition;
  if (!cond) return null;
  const source = allQuestions(content).find((x) => x.id === cond.questionId);
  const name = source ? `"${questionLabel(source)}"` : "a removed question";
  if (cond.anyOf && source && isChoice(source)) {
    const labels = (source.options ?? []).filter((o) => cond.anyOf!.includes(o.id)).map((o) => o.label || "Untitled option");
    return `Shows when ${name} is ${labels.join(" or ") || "an answer"}`;
  }
  if (cond.compare) return `Shows when ${name} ${OPS[cond.compare.op] ?? cond.compare.op} ${cond.compare.value}`;
  return `Shows when ${name} is answered`;
}

function QuestionCard({ content, q, editable, actions }: { content: Content; q: Question; editable: boolean; actions: SectionActions }) {
  const label = questionLabel(q);
  const condition = conditionText(content, q);
  return (
    <div className={q.enabled === false ? "ga-builder__question is-off" : "ga-builder__question"} id={`question-${q.id}`} tabIndex={-1}>
      {editable && actions.selecting && (
        <input
          type="checkbox"
          className="ga-builder__select"
          aria-label={`Select ${label}`}
          checked={actions.isSelected(q.id)}
          onChange={() => actions.toggleSelected(q.id)}
        />
      )}
      <div className="ga-builder__question-main">
        <p className="ga-builder__question-text">{label}</p>
        <ul className="ga-forms-chips" aria-label="Details">
          <li className="ga-forms-badge">{TYPE_NAMES[q.type] ?? q.type}</li>
          {q.enabled === false ? <li className="ga-forms-badge ga-forms-badge--off">Off</li> : null}
          {q.required ? <li className="ga-forms-badge">Mandatory</li> : null}
          {isChoice(q) && (q.options ?? []).some((o) => o.failed) ? <li className="ga-forms-badge">Has failed answers</li> : null}
          {isChoice(q) && q.actionRequired ? <li className="ga-forms-badge">Raises an action</li> : null}
          {isChoice(q) && ((q.notifyOnFail?.userIds?.length ?? 0) > 0 || (q.notifyOnFail?.roleIds?.length ?? 0) > 0) ? (
            <li className="ga-forms-badge">Emails on fail</li>
          ) : null}
          {q.picture ? <li className="ga-forms-badge">Picture</li> : null}
          {(q.tagIds ?? []).map((t) => (
            <li key={t} className="ga-forms-badge ga-forms-badge--tag">
              {actions.tagLabel(t)}
            </li>
          ))}
        </ul>
        {isChoice(q) && (q.options?.length ?? 0) > 0 ? (
          // Each answer as a chip with its colour and score, so a checklist reads without opening
          // each question (018 T8). The colour is never the only signal: the answer is in words.
          <ul className="ga-forms-answers" aria-label={`Answers to ${label}`}>
            {(q.options ?? []).map((o) => (
              <li key={o.id} className="ga-forms-answer">
                <span className={`ga-forms-answer__dot ga-forms-answer__dot--${o.colour ?? "grey"}`} aria-hidden="true" />
                {o.label || "Untitled option"}
                {content.scoring !== false && !o.na && o.score !== null && o.score !== undefined ? (
                  <>
                    <span className="ga-visually-hidden">, score </span>
                    <span className="ga-forms-answer__score">{o.score}</span>
                  </>
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}
        {condition ? <p className="ga-forms-card__meta">{condition}</p> : null}
      </div>
      {editable && (
        <RowMenu
          label={`Actions for ${label}`}
          items={[
            { label: "Edit", onSelect: () => actions.question.edit(q.id) },
            { label: "Duplicate", onSelect: () => actions.question.duplicate(q.id) },
            { label: "Move to section", onSelect: () => actions.question.moveTo(q.id) },
            { label: "Remove", onSelect: () => actions.question.remove(q.id), tone: "danger" },
          ]}
        />
      )}
    </div>
  );
}

function RenameForm({
  container,
  onSave,
  onCancel,
}: {
  container: Section | Subsection;
  onSave: (change: { title: string; help: string }) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(container.title ?? "");
  const [help, setHelp] = useState(container.help ?? "");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSave({ title: title.trim(), help: help.trim() });
  };
  return (
    <form className="ga-builder__rename" onSubmit={submit} onKeyDown={(e) => e.key === "Escape" && onCancel()}>
      <TextField label="Section title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} autoFocus />
      <TextArea label="Help text" hint="Shown to the auditor under the title." value={help} maxLength={1000} onChange={(e) => setHelp(e.target.value)} />
      <div className="ga-actions">
        <Button type="submit" variant="primary" size="sm">
          Save section
        </Button>
        <Button size="sm" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/** A section or sub-section with its questions (FR-003-11, FR-003-17). */
export function SectionView({ content, container, level, editable, reorderable, collapsed, matches, actions }: Props) {
  const headingId = useId();
  const [renaming, setRenaming] = useState(false);
  const title = container.title?.trim() || (level === "section" ? "Untitled section" : "Untitled sub-section");
  const isCollapsed = collapsed.has(container.id);
  const questions = (container.questions ?? []).filter((q) => !matches || matches.has(q.id));
  const subsections = level === "section" ? ((container as Section).subsections ?? []) : [];
  const Heading = level === "section" ? "h3" : "h4";
  const kind = level === "section" ? "section" : "sub-section";

  return (
    <section className={`ga-builder__${level}`} aria-labelledby={headingId}>
      <header className="ga-builder__section-head">
        <button
          type="button"
          className="ga-builder__toggle"
          aria-expanded={!isCollapsed}
          aria-label={`${isCollapsed ? "Expand" : "Collapse"} ${title}`}
          onClick={() => actions.toggle(container.id)}
        >
          <span aria-hidden="true">{isCollapsed ? "▸" : "▾"}</span>
        </button>
        <Heading id={headingId} className="ga-builder__section-title">
          {title}
        </Heading>
        {editable && !renaming && (
          <span className="ga-actions">
            <Button size="sm" variant="ghost" onClick={() => setRenaming(true)} aria-label={`Rename ${kind} ${title}`}>
              Rename
            </Button>
            {level === "section" && (
              <Button size="sm" variant="ghost" onClick={() => actions.addSubsection(container.id)} aria-label={`Add sub-section to ${title}`}>
                Add sub-section
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={() => actions.remove(container.id)} aria-label={`Remove ${kind} ${title}`}>
              Remove
            </Button>
          </span>
        )}
      </header>
      {renaming && (
        <RenameForm
          container={container}
          onCancel={() => setRenaming(false)}
          onSave={(change) => {
            actions.rename(container.id, change);
            setRenaming(false);
          }}
        />
      )}
      {!isCollapsed && (
        <div className="ga-builder__section-body">
          {container.help ? <p className="ga-forms-card__meta">{container.help}</p> : null}
          {questions.length === 0 ? (
            <p className="ga-forms-card__meta">{matches ? "No matching questions." : "No questions yet."}</p>
          ) : (
            <ReorderList
              label={`Questions in ${title}`}
              items={questions}
              getKey={(q) => q.id}
              getLabel={questionLabel}
              disabled={!editable || !reorderable}
              onMove={(from, to) => actions.moveQuestion(container.id, from, to)}
              renderItem={(q) => <QuestionCard content={content} q={q} editable={editable} actions={actions} />}
            />
          )}
          {editable && (
            <div>
              <Button size="sm" onClick={() => actions.addQuestion(container.id, title)} aria-label={`Add question to ${title}`}>
                Add question
              </Button>
            </div>
          )}
          {subsections.length > 0 && (
            <ReorderList
              className="ga-builder__subsections"
              label={`Sub-sections in ${title}`}
              items={subsections}
              getKey={(s) => s.id}
              getLabel={(s) => s.title?.trim() || "Untitled sub-section"}
              disabled={!editable || !reorderable}
              onMove={(from, to) => actions.moveSubsection(container.id, from, to)}
              renderItem={(sub) => (
                <SectionView
                  content={content}
                  container={sub}
                  level="subsection"
                  editable={editable}
                  reorderable={reorderable}
                  collapsed={collapsed}
                  matches={matches}
                  actions={actions}
                />
              )}
            />
          )}
        </div>
      )}
    </section>
  );
}
