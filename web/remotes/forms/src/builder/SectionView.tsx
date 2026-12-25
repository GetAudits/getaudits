import { Button, TextArea, TextField } from "@getaudits/ui-kit";
import { ReorderList, type ItemMoves } from "@getaudits/ui-parts/reorder";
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
  /** The question whose settings are open. */
  openId: string | null;
  /** A question's place in the whole checklist. */
  numberOf: (questionId: string) => number;
  /** Starts bulk edit with this question selected. */
  startSelecting: (questionId: string) => void;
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
  /** The moves open to this section among its neighbours. */
  moves?: ItemMoves;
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

/** What is unusual about a question, in a few words each (FR-029-06). */
function flagsOf(q: Question): string[] {
  const emails = isChoice(q) && ((q.notifyOnFail?.userIds?.length ?? 0) > 0 || (q.notifyOnFail?.roleIds?.length ?? 0) > 0);
  return [
    ...(q.enabled === false ? ["Off"] : []),
    ...(isChoice(q) && q.actionRequired ? ["Raises an action"] : []),
    ...(emails ? ["Emails on fail"] : []),
    ...(q.picture ? ["Picture"] : []),
  ];
}

/**
 * One question as a numbered row. The question is a button that covers the row, so a click
 * anywhere opens its settings; the checkbox and the menu sit above it.
 */
function QuestionRow({ content, q, editable, actions, moves }: { content: Content; q: Question; editable: boolean; actions: SectionActions; moves: ItemMoves }) {
  const label = questionLabel(q);
  const condition = conditionText(content, q);
  const answers = isChoice(q) ? (q.options ?? []) : [];
  const flags = flagsOf(q);
  const tags = q.tagIds ?? [];
  const open = actions.openId === q.id;
  return (
    <div className="ga-builder__question" data-off={q.enabled === false || undefined} data-open={open || undefined} id={`question-${q.id}`} tabIndex={-1}>
      {editable && actions.selecting ? (
        <input
          type="checkbox"
          className="ga-builder__select"
          aria-label={`Select ${label}`}
          checked={actions.isSelected(q.id)}
          onChange={() => actions.toggleSelected(q.id)}
        />
      ) : (
        <span className="ga-builder__number">{actions.numberOf(q.id)}</span>
      )}
      <div className="ga-builder__question-main">
        {editable ? (
          <button
            type="button"
            className="ga-builder__question-text"
            aria-current={open || undefined}
            onClick={() => (actions.selecting ? actions.toggleSelected(q.id) : actions.question.edit(q.id))}
          >
            {label}
          </button>
        ) : (
          <p className="ga-builder__question-text">{label}</p>
        )}
        <div className="ga-builder__answers">
          {q.type === "single-choice" && answers.length > 0 ? null : <span>{TYPE_NAMES[q.type] ?? q.type}</span>}
          {answers.length > 0 ? (
            <ul className="ga-forms-answers" aria-label={`Answers to ${label}`}>
              {answers.map((o) => (
                <li key={o.id} className="ga-forms-answer">
                  <span className={`ga-forms-answer__dot ga-forms-answer__dot--${o.colour ?? "grey"}`} data-failed={o.failed || undefined} aria-hidden="true" />
                  {o.label || "Untitled option"}
                  {content.scoring !== false && !o.na && o.score !== null && o.score !== undefined ? (
                    <>
                      <span className="ga-visually-hidden">, score </span>
                      <span className="ga-forms-answer__score">{o.score}</span>
                    </>
                  ) : null}
                  {o.failed ? <span className="ga-visually-hidden">, fails</span> : null}
                </li>
              ))}
            </ul>
          ) : null}
          {q.required ? null : <span>Optional</span>}
        </div>
        {condition ? <p className="ga-builder__condition">{condition}</p> : null}
      </div>
      {flags.length > 0 || tags.length > 0 ? (
        <ul className="ga-builder__flags" aria-label={`Details of ${label}`}>
          {flags.map((f) => (
            <li key={f}>{f}</li>
          ))}
          {tags.map((t) => (
            <li key={t} data-tag>
              {actions.tagLabel(t)}
            </li>
          ))}
        </ul>
      ) : null}
      {editable && (
        <span className="ga-builder__menu" data-reorder-menu>
          <RowMenu
            label={`Actions for ${label}`}
            items={[
              { label: "Edit", onSelect: () => actions.question.edit(q.id) },
              { label: "Duplicate", onSelect: () => actions.question.duplicate(q.id) },
              ...(moves.up ? [{ label: "Move up", onSelect: moves.up }] : []),
              ...(moves.down ? [{ label: "Move down", onSelect: moves.down }] : []),
              { label: "Move to section", onSelect: () => actions.question.moveTo(q.id) },
              ...(actions.selecting ? [] : [{ label: "Select several", onSelect: () => actions.startSelecting(q.id) }]),
              { label: "Remove", onSelect: () => actions.question.remove(q.id), tone: "danger" as const },
            ]}
          />
        </span>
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

/** A section or sub-section: its heading, one menu, and its questions as rows (FR-029-05, FR-029-08). */
export function SectionView({ content, container, level, editable, reorderable, collapsed, matches, actions, moves = {} }: Props) {
  const headingId = useId();
  const [renaming, setRenaming] = useState(false);
  const title = container.title?.trim() || (level === "section" ? "Untitled section" : "Untitled sub-section");
  const isCollapsed = collapsed.has(container.id);
  const questions = (container.questions ?? []).filter((q) => !matches || matches.has(q.id));
  const subsections = level === "section" ? ((container as Section).subsections ?? []) : [];
  const total = (container.questions?.length ?? 0) + subsections.reduce((n, s) => n + (s.questions?.length ?? 0), 0);
  const Heading = level === "section" ? "h3" : "h4";
  const kind = level === "section" ? "section" : "sub-section";

  return (
    <section className={`ga-builder__${level}`} id={`section-${container.id}`} data-section={container.id} tabIndex={-1} aria-labelledby={headingId}>
      <header className="ga-builder__section-head">
        <button
          type="button"
          className="ga-builder__toggle"
          aria-expanded={!isCollapsed}
          aria-label={`${isCollapsed ? "Expand" : "Collapse"} ${title}`}
          onClick={() => actions.toggle(container.id)}
        >
          <span aria-hidden="true" />
        </button>
        <Heading id={headingId} className="ga-builder__section-title">
          {title}
        </Heading>
        <span className="ga-builder__count">{`${total} ${total === 1 ? "question" : "questions"}`}</span>
        {editable && (
          <span className="ga-builder__menu" data-reorder-menu>
            <RowMenu
              label={`Actions for ${kind} ${title}`}
              items={[
                { label: `Rename ${kind}`, onSelect: () => setRenaming(true) },
                ...(level === "section" ? [{ label: "Add sub-section", onSelect: () => actions.addSubsection(container.id) }] : []),
                ...(moves.up ? [{ label: "Move up", onSelect: moves.up }] : []),
                ...(moves.down ? [{ label: "Move down", onSelect: moves.down }] : []),
                { label: `Remove ${kind}`, onSelect: () => actions.remove(container.id), tone: "danger" as const },
              ]}
            />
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
              quiet
              label={`Questions in ${title}`}
              items={questions}
              getKey={(q) => q.id}
              getLabel={questionLabel}
              disabled={!editable || !reorderable}
              onMove={(from, to) => actions.moveQuestion(container.id, from, to)}
              renderItem={(q, _index, m) => <QuestionRow content={content} q={q} editable={editable} actions={actions} moves={m} />}
            />
          )}
          {editable && (
            <button type="button" className="ga-builder__add" onClick={() => actions.addQuestion(container.id, title)} aria-label={`Add question to ${title}`}>
              Add question
            </button>
          )}
          {subsections.length > 0 && (
            <ReorderList
              quiet
              className="ga-builder__subsections"
              label={`Sub-sections in ${title}`}
              items={subsections}
              getKey={(s) => s.id}
              getLabel={(s) => s.title?.trim() || "Untitled sub-section"}
              disabled={!editable || !reorderable}
              onMove={(from, to) => actions.moveSubsection(container.id, from, to)}
              renderItem={(sub, _index, m) => (
                <SectionView
                  content={content}
                  container={sub}
                  level="subsection"
                  editable={editable}
                  reorderable={reorderable}
                  collapsed={collapsed}
                  matches={matches}
                  actions={actions}
                  moves={m}
                />
              )}
            />
          )}
        </div>
      )}
    </section>
  );
}
