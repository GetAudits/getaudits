import { useHost } from "@getaudits/host-contract";
import { Button, DataTable, EmptyState, ErrorPanel, SelectField, Spinner, TextField, type Column } from "@getaudits/ui-kit";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import type { AnswerHit, PageAnswerHit, QuestionPicks } from "../api/generated/analytics/types.gen";
import { MultiPick } from "../filters/FilterPanel";
import { useFilters, useOptions } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day } from "../shared/format";
import { useResource } from "../shared/useResource";

const SIZES = [25, 50, 100] as const;
type Mode = "value" | "text";

type Applied = { checklistId: string; sections: string[]; questionId: string; mode: Mode; term: string };

/** Dynamic search: answers to one checklist, narrowed by section, question and value (FR-007-22). */
export function AnswerSearchPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const options = useOptions();
  const [checklistId, setChecklistId] = useState("");
  const [sections, setSections] = useState<string[]>([]);
  const [questionId, setQuestionId] = useState("");
  const [mode, setMode] = useState<Mode>("value");
  const [term, setTerm] = useState("");
  const [applied, setApplied] = useState<Applied | null>(null);
  const [table, setTable] = useState<{ page: number; size: number }>({ page: 1, size: 25 });

  // The questions of the chosen checklist, for the section and "Search property" pickers.
  const pickQuery = checklistId ? query({ checklistId }) : "";
  const picks = useResource<QuestionPicks | null>(
    (signal) =>
      checklistId ? analyticsFetch<QuestionPicks>(apiClient, "/search/answers/questions", { query: pickQuery, signal }) : Promise.resolve(null),
    pickQuery,
  );
  useEffect(() => {
    setSections([]);
    setQuestionId("");
  }, [checklistId]);

  const sectionChoices = (picks.data?.sections ?? [])
    .filter((s) => s.id !== null && s.id !== undefined)
    .map((s) => ({ id: s.id as string, name: s.title ?? "Untitled section" }));
  const questions = (picks.data?.sections ?? [])
    .filter((s) => sections.length === 0 || (s.id !== null && s.id !== undefined && sections.includes(s.id)))
    .flatMap((s) => s.questions.map((qn) => ({ value: qn.id, label: qn.text ?? "Untitled question" })));
  useEffect(() => {
    if (questionId && !questions.some((qn) => qn.value === questionId)) setQuestionId("");
  }, [questionId, questions]);

  let q = "";
  if (applied) {
    const params = new URLSearchParams(
      query({
        checklistId: applied.checklistId,
        questionId: applied.questionId || undefined,
        [applied.mode]: applied.term.trim() || undefined,
        page: String(table.page),
        size: String(table.size),
      }).replace(/^\?/, ""),
    );
    for (const s of applied.sections) params.append("section", s);
    q = `?${params.toString()}`;
  }
  const result = useResource<PageAnswerHit | null>(
    (signal) => (applied ? analyticsFetch<PageAnswerHit>(apiClient, "/search/answers", { query: q, signal }) : Promise.resolve(null)),
    q,
  );
  const d = result.data ?? null;

  const search = (e: FormEvent) => {
    e.preventDefault();
    if (!checklistId) return;
    setApplied({ checklistId, sections, questionId, mode, term });
    setTable((t) => ({ ...t, page: 1 }));
  };
  const clear = () => {
    setChecklistId("");
    setTerm("");
    setMode("value");
    setApplied(null);
  };

  const columns: Column<AnswerHit>[] = [
    { key: "reportNo", header: "Report number", render: (r) => <Link to={`/reports/${r.auditId}`}>{r.reportNo}</Link> },
    { key: "locationName", header: "Location", render: (r) => r.locationName ?? "" },
    { key: "auditDate", header: "Date", render: (r) => day(r.auditDate) },
    { key: "sectionTitle", header: "Section", render: (r) => r.sectionTitle ?? "" },
    { key: "questionText", header: "Question", render: (r) => r.questionText ?? "" },
    { key: "answer", header: "Answer", render: (r) => r.answer ?? "" },
    { key: "comment", header: "Comment", render: (r) => r.comment ?? "" },
  ];

  return (
    <AnalyticsPage root={root} title="Dynamic search" description="Find answers to one checklist's questions.">
      <form onSubmit={search} className="an-conditions" aria-label="Answer search" noValidate>
        <div className="an-toolbar">
          <SelectField
            label="Checklist"
            required
            placeholder="Choose a checklist"
            value={checklistId}
            options={(options.data?.checklists ?? []).map((c) => ({ value: c.id, label: c.name ?? "Untitled checklist" }))}
            onChange={(e) => setChecklistId(e.target.value)}
          />
          {checklistId && picks.status === "loading" && !picks.data ? <Spinner label="Loading the questions" /> : null}
          {checklistId && picks.status === "error" ? (
            <ErrorPanel title="The questions could not be loaded" message={picks.message} onRetry={picks.reload} />
          ) : null}
          {checklistId && picks.data ? (
            <>
              <MultiPick label="Sections" choices={sectionChoices} chosen={sections} onChange={setSections} />
              <SelectField
                label="Search property"
                placeholder="Any question"
                value={questionId}
                options={questions}
                onChange={(e) => setQuestionId(e.target.value)}
              />
            </>
          ) : null}
        </div>
        <div className="an-toolbar">
          <SelectField
            label="Search by"
            value={mode}
            options={[
              { value: "value", label: "Answer equals" },
              { value: "text", label: "Answer or comment contains" },
            ]}
            onChange={(e) => setMode(e.target.value as Mode)}
          />
          <TextField label={mode === "value" ? "Answer" : "Text"} maxLength={200} value={term} onChange={(e) => setTerm(e.target.value)} />
          <Button type="submit" variant="primary" disabled={!checklistId}>
            Search
          </Button>
          <Button variant="ghost" onClick={clear} disabled={!checklistId && applied === null}>
            Clear
          </Button>
        </div>
      </form>
      {applied === null ? (
        <EmptyState title="Choose a checklist to search its answers" />
      ) : result.status === "error" ? (
        <ErrorPanel title="The search could not be run" message={result.message} onRetry={result.reload} />
      ) : (
        <DataTable
          caption="Answers found"
          columns={columns}
          rows={d?.items ?? []}
          getRowId={(r) => `${r.auditId}-${r.questionId ?? r.questionText ?? ""}`}
          page={d?.page ?? table.page}
          size={d?.size ?? table.size}
          total={d?.total ?? 0}
          sizeOptions={[...SIZES]}
          onChange={(next) => setTable({ page: next.page, size: next.size })}
          loading={result.status === "loading"}
          emptyState={<EmptyState title="No answers match" />}
        />
      )}
    </AnalyticsPage>
  );
}
