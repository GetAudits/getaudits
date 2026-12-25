import { useCan } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, PageHeader, Spinner, useToast } from "@getaudits/ui-kit";
import { BarChart } from "@getaudits/ui-parts/charts";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { useFormsClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { ACTIONS } from "../features";
import { ChecklistContent, type Content } from "../shared/ChecklistContent";
import { Tabs } from "../shared/Choice";
import { useLookups } from "../shared/useLookups";
import { ChecklistDetailsDialog } from "./ChecklistDetailsDialog";
import {
  countsOf,
  getSampleReport,
  getTemplate,
  STANDARD_NOTE,
  useTemplate,
  type SampleReportOut,
  type TemplateOut,
} from "./templatesApi";

type Tab = "preview" | "sample";

type Props = {
  libraryPath: string;
  builderPath: (id: string) => string;
};

/** Loads one resource for the current id; `null` until it arrives. */
function useLoad<T>(load: (signal: AbortSignal) => Promise<T>, deps: unknown[]) {
  const [value, setValue] = useState<T | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setValue(null);
    setError(null);
    load(abort.signal).then(setValue, (err: unknown) => {
      if (!isAbort(err) && !abort.signal.aborted) setError(problemOf(err));
    });
    return () => abort.abort();
    // `deps` names what `load` reads; `load` itself is a new function on every render.
  }, [...deps, attempt]);
  return { value, error, retry: () => setAttempt((a) => a + 1) };
}

const percent = (v: number) => `${Math.round(v)}%`;

/** One library template: Preview and Sample report, and Use this template (FR-008-11 to 14). */
export function TemplatePage({ libraryPath, builderPath }: Props) {
  const id = useParams().id ?? "";
  const client = useFormsClient();
  const navigate = useNavigate();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.create);
  const [tab, setTab] = useState<Tab>("preview");
  const [using, setUsing] = useState(false);
  const template = useLoad((signal) => getTemplate(client, id, signal), [client, id]);

  if (template.error) {
    if (template.error.status === 404) {
      return (
        <EmptyState title="Template not found" action={<Link to={libraryPath}>Back to the template library</Link>} />
      );
    }
    return <ErrorPanel title="Could not load the template" message={template.error.message} onRetry={template.retry} />;
  }
  const t = template.value;
  if (!t) return <Spinner label="Loading template" />;

  return (
    <>
      <p>
        <Link to={libraryPath}>Back to the template library</Link>
      </p>
      <PageHeader title={t.name} />
      {/* The summary stays in view while the preview scrolls; on a phone it sits above the
          preview and Use this template rides in a bottom bar (018 FR-018-13). */}
      <div className="ga-forms-template">
        <aside className="ga-forms-template__summary" aria-label="About this template">
          <p className="ga-forms-card__meta">{`${t.industryLabel}. ${countsOf(t)}. Version ${t.version}.`}</p>
          <p>{t.description}</p>
          {t.standardNamed ? <p className="ga-forms-note">{STANDARD_NOTE}</p> : null}
          {canCreate ? (
            <div className="ga-forms-template__action">
              <Button variant="primary" onClick={() => setUsing(true)}>
                Use this template
              </Button>
            </div>
          ) : null}
        </aside>
        <div className="ga-forms-template__main">
          <Tabs
            label="Template views"
            value={tab}
            options={[
              { value: "preview", label: "Preview" },
              { value: "sample", label: "Sample report" },
            ]}
            onChange={setTab}
          >
            {tab === "preview" ? <ChecklistContent content={t.content as unknown as Content} /> : <SampleReport id={t.id} />}
          </Tabs>
        </div>
      </div>
      {using ? (
        <UseDialog
          t={t}
          onClose={() => setUsing(false)}
          onUsed={(made) => {
            setUsing(false);
            toast.show({ tone: "success", message: `${made.name} created from the template. Review it, then publish.` });
            navigate(builderPath(made.id));
          }}
        />
      ) : null}
    </>
  );
}

function UseDialog({ t, onClose, onUsed }: { t: TemplateOut; onClose: () => void; onUsed: (made: { id: string; name: string }) => void }) {
  const client = useFormsClient();
  const lookups = useLookups();
  return (
    <ChecklistDetailsDialog
      lookups={lookups}
      title="Use this template"
      initialName={t.name}
      submitLabel="Create and open"
      onClose={onClose}
      onSave={async (body) => onUsed(await useTemplate(client, t.id, { ...body, description: body.description || t.description }))}
    />
  );
}

/** The template answered with its sample answers and scored by the service (FR-008-11, AC-008-03). */
function SampleReport({ id }: { id: string }) {
  const client = useFormsClient();
  const report = useLoad<SampleReportOut>((signal) => getSampleReport(client, id, signal), [client, id]);
  if (report.error) {
    return <ErrorPanel title="Could not load the sample report" message={report.error.message} onRetry={report.retry} />;
  }
  const r = report.value;
  if (!r) return <Spinner label="Loading sample report" />;
  const total = r.percentage === null ? `${r.score} of ${r.maxScore}` : `${percent(r.percentage)} (${r.score} of ${r.maxScore})`;
  return (
    <section aria-label="Sample report">
      <p className="ga-forms-card__meta">Filled in with made up answers to show what a report looks like.</p>
      <h2>Score: {total}</h2>
      <BarChart
        title="Score by section"
        labelHeader="Section"
        valueLabel="Score %"
        max={100}
        format={percent}
        data={r.sections.map((s) => ({ id: s.id, label: s.title, value: s.percentage }))}
      />
      <h2>Failed answers</h2>
      {r.failed.length === 0 ? (
        <p>No failed answers.</p>
      ) : (
        <ul>
          {r.failed.map((f) => (
            <li key={f.questionId}>
              <strong>{f.questionText}</strong> <span className="ga-forms-card__meta">{f.sectionTitle}</span>: {f.answer}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
