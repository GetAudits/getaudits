import { Button, Dialog, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useFormsClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import type { Content, Question } from "../shared/ChecklistContent";
import { CoverageBar, questionsOf } from "./Coverage";
import { countsOf, getTemplate, STANDARD_NOTE, type TemplateCard } from "./templatesApi";

type Props = {
  template: TemplateCard;
  href: string;
  onClose: () => void;
  /** Left out for people who cannot make checklists. */
  onUse?: () => void;
};

/** Every section's questions, its sub-sections' included, by section id. */
function questionsBySection(content: Content): Map<string, Question[]> {
  return new Map(
    content.pages.flatMap((p) =>
      p.sections.map((s) => [s.id, [...s.questions, ...(s.subsections ?? []).flatMap((sub) => sub.questions)]] as const),
    ),
  );
}

/** A template beside the list: what it covers, section by section, and Use this template (FR-008-19). */
export function QuickLook({ template: t, href, onClose, onUse }: Props) {
  const client = useFormsClient();
  const [questions, setQuestions] = useState<Map<string, Question[]> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const abort = new AbortController();
    getTemplate(client, t.id, abort.signal).then(
      (full) => setQuestions(questionsBySection(full.content as unknown as Content)),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client, t.id]);

  return (
    <Dialog
      open
      placement="end"
      closeOnOverlayClick
      title={t.name}
      description={
        <>
          <p className="ga-forms-look__meta">{`${t.industryLabel}. ${countsOf(t)}.`}</p>
          <p className="ga-forms-look__meta">{t.description}</p>
        </>
      }
      onClose={onClose}
      footer={
        <>
          <Link className="ga-forms-look__full" to={href}>
            Full preview and sample report
          </Link>
          {onUse ? (
            <Button variant="primary" onClick={onUse}>
              Use this template
            </Button>
          ) : null}
        </>
      }
    >
      {t.standardNamed ? <p className="ga-forms-note">{STANDARD_NOTE}</p> : null}
      <CoverageBar sections={t.sections} />
      {error ? (
        <p className="ga-field__error" role="alert">
          {`The questions could not be loaded. ${error}`}
        </p>
      ) : null}
      {t.sections?.map((s, i) => (
        <details key={s.id} className="ga-forms-look__section" open={i === 0}>
          <summary>
            <span>{s.title}</span>
            <span className="ga-forms-card__meta">{questionsOf(s.questionCount)}</span>
          </summary>
          {questions ? (
            <ol>
              {(questions.get(s.id) ?? []).map((q) => (
                <li key={q.id}>{q.text}</li>
              ))}
            </ol>
          ) : error ? null : (
            <Spinner label={`Loading ${s.title}`} />
          )}
        </details>
      ))}
    </Dialog>
  );
}
