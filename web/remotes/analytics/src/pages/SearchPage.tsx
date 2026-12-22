import { useHost } from "@getaudits/host-contract";
import { Button, DataTable, EmptyState, ErrorPanel, FormErrors, Instrument, SelectField, TextField, type Column } from "@getaudits/ui-kit";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import type { AuditHit, Condition, PageAuditHit } from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day } from "../shared/format";
import { useResource } from "../shared/useResource";

type Kind = "number" | "date" | "text" | "status";
type Op = Condition["op"];

/** The fields and conditions the analytics service accepts (FR-007-21; routes/search.py). */
export const FIELDS: { key: string; label: string; kind: Kind }[] = [
  { key: "score", label: "Score (%)", kind: "number" },
  { key: "rating", label: "Rating", kind: "text" },
  { key: "failedAnswers", label: "Failed answers count", kind: "number" },
  { key: "checklist", label: "Checklist", kind: "text" },
  { key: "location", label: "Location", kind: "text" },
  { key: "auditor", label: "Auditor", kind: "text" },
  { key: "auditDate", label: "Audit date", kind: "date" },
  { key: "reportNo", label: "Report number", kind: "text" },
  { key: "status", label: "Status", kind: "status" },
];
const OPS: Record<Kind, Op[]> = {
  number: ["eq", "ne", "gt", "lt", "between", "empty"],
  date: ["eq", "ne", "gt", "lt", "between", "empty"],
  text: ["eq", "ne", "contains", "empty"],
  status: ["eq", "ne"],
};
const OP_LABELS: Record<Op, string> = {
  eq: "Equals",
  ne: "Not equal",
  gt: "Greater than",
  lt: "Less than",
  between: "Between",
  contains: "Contains",
  empty: "Is empty",
};
const STATUSES = [
  { value: "submitted", label: "Submitted" },
  { value: "in_progress", label: "In progress" },
];
export const MAX_CONDITIONS = 20;
const SIZES = [25, 50, 100] as const;

type Draft = { id: number; field: string; op: Op; value: string; value2: string };

const kindOf = (field: string): Kind => FIELDS.find((f) => f.key === field)?.kind ?? "text";

/** What is wrong with one value, in words, or undefined when it can be sent. */
function valueProblem(kind: Kind, v: string): string | undefined {
  if (!v.trim()) return "Enter a value.";
  if (kind === "number" && Number.isNaN(Number(v))) return "Enter a number.";
  if (kind === "date" && !/^\d{4}-\d{2}-\d{2}$/.test(v)) return "Choose a date.";
  return undefined;
}

/**
 * What is wrong with each value of a condition, so each input shows its own problem (CodeAnt,
 * PR #370); empty when the condition can be sent.
 */
export function draftProblems(d: Draft): { value?: string; value2?: string } {
  if (d.op === "empty") return {};
  const kind = kindOf(d.field);
  const out: { value?: string; value2?: string } = {};
  const first = valueProblem(kind, d.value);
  if (first) out.value = first;
  if (d.op === "between") {
    const second = valueProblem(kind, d.value2);
    if (second) out.value2 = second;
  }
  return out;
}

const hasProblem = (p: { value?: string; value2?: string }) => Boolean(p.value || p.value2);

function toCondition(d: Draft): Condition {
  if (d.op === "empty") return { field: d.field, op: d.op };
  const kind = kindOf(d.field);
  const read = (v: string) => (kind === "number" ? Number(v) : v.trim());
  return d.op === "between"
    ? { field: d.field, op: d.op, value: read(d.value), value2: read(d.value2) }
    : { field: d.field, op: d.op, value: read(d.value) };
}

/** A value input; its label carries the condition number, so each condition's controls are told apart (CodeAnt, PR #369). */
function ValueInput({ draft, which, n, id, error, onChange }: { draft: Draft; which: "value" | "value2"; n: number; id: string; error?: string; onChange: (v: string) => void }) {
  const kind = kindOf(draft.field);
  const label = which === "value2" ? `Second value ${n}` : `Value ${n}`;
  const value = draft[which];
  if (kind === "status") {
    return <SelectField id={id} label={label} value={value} options={STATUSES} error={error} onChange={(e) => onChange(e.target.value)} />;
  }
  return (
    <TextField
      id={id}
      label={label}
      required
      type={kind === "date" ? "date" : kind === "number" ? "number" : "text"}
      inputMode={kind === "number" ? "decimal" : undefined}
      maxLength={kind === "text" ? 200 : undefined}
      value={value}
      error={error}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

/** Smart search: audits that meet every condition, within the filters and the user's access (FR-007-21). */
export function SearchPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [nextId, setNextId] = useState(1);
  const [applied, setApplied] = useState<Condition[] | null>(null);
  const [table, setTable] = useState<{ page: number; size: number }>({ page: 1, size: 25 });
  const [checked, setChecked] = useState(false);

  const q = query({ page: String(table.page), size: String(table.size) });
  const key = applied === null ? "" : `${q}|${JSON.stringify(applied)}`;
  const result = useResource<PageAuditHit | null>(
    (signal) =>
      applied === null
        ? Promise.resolve(null)
        : analyticsFetch<PageAuditHit>(apiClient, "/search/audits", { query: q, method: "POST", body: { conditions: applied }, signal }),
    key,
  );
  const d = result.data ?? null;

  const change = (id: number, patch: Partial<Draft>) =>
    setDrafts((all) =>
      all.map((x) => {
        if (x.id !== id) return x;
        const next = { ...x, ...patch };
        if (patch.field && kindOf(patch.field) !== kindOf(x.field)) {
          next.op = OPS[kindOf(patch.field)][0] ?? "eq";
          next.value = kindOf(patch.field) === "status" ? "submitted" : "";
          next.value2 = "";
        }
        return next;
      }),
    );
  const add = () => {
    setDrafts((all) => [...all, { id: nextId, field: "score", op: "lt", value: "", value2: "" }]);
    setNextId((n) => n + 1);
  };
  const clear = () => {
    setDrafts([]);
    setApplied(null);
    setChecked(false);
    setTable((t) => ({ ...t, page: 1 }));
  };
  const problems = drafts.map(draftProblems);
  const search = (e: FormEvent) => {
    e.preventDefault();
    setChecked(true);
    if (problems.some(hasProblem)) return;
    setApplied(drafts.map(toCondition));
    setTable((t) => ({ ...t, page: 1 }));
  };

  const columns: Column<AuditHit>[] = [
    { key: "reportNo", header: "Report number", render: (r) => <Link to={`/reports/${r.auditId}`}>{r.reportNo}</Link> },
    { key: "checklistName", header: "Checklist", render: (r) => r.checklistName ?? "" },
    { key: "locationName", header: "Location", render: (r) => r.locationName ?? "" },
    { key: "auditDate", header: "Date", render: (r) => day(r.auditDate) },
    { key: "auditorName", header: "Auditor", render: (r) => r.auditorName ?? "" },
    { key: "score", header: "Score", render: (r) => <Instrument size="sm" value={r.score} emptyText="No data" /> },
    { key: "status", header: "Status", render: (r) => (r.status === "in_progress" ? "In progress" : "Submitted") },
  ];

  return (
    <AnalyticsPage root={root} title="Smart search" description="Find audits that meet every condition you add.">
      <form onSubmit={search} className="an-conditions" aria-label="Search conditions" noValidate>
        {checked ? (
          <FormErrors
            errors={drafts.flatMap((x, i) => {
              const p = problems[i] ?? {};
              return [
                ...(p.value ? [{ message: `Condition ${i + 1}, value: ${p.value}`, field: `cond-${x.id}-value` }] : []),
                ...(p.value2 ? [{ message: `Condition ${i + 1}, second value: ${p.value2}`, field: `cond-${x.id}-value2` }] : []),
              ];
            })}
          />
        ) : null}
        {drafts.length === 0 ? <p>No conditions yet. Add a filter, or search to list every audit for the filters above.</p> : null}
        <ol className="an-conditions__list">
          {drafts.map((x, i) => (
            <li key={x.id} className="an-conditions__row">
              <fieldset>
                <legend className="ga-visually-hidden">Condition {i + 1}</legend>
                <SelectField
                  label={`Field ${i + 1}`}
                  value={x.field}
                  options={FIELDS.map((f) => ({ value: f.key, label: f.label }))}
                  onChange={(e) => change(x.id, { field: e.target.value })}
                />
                <SelectField
                  label={`Condition ${i + 1}`}
                  value={x.op}
                  options={OPS[kindOf(x.field)].map((o) => ({ value: o, label: OP_LABELS[o] }))}
                  onChange={(e) => change(x.id, { op: e.target.value as Op })}
                />
                {x.op === "empty" ? null : (
                  <ValueInput draft={x} which="value" n={i + 1} id={`cond-${x.id}-value`} error={checked ? problems[i]?.value : undefined} onChange={(v) => change(x.id, { value: v })} />
                )}
                {x.op === "between" ? <ValueInput draft={x} which="value2" n={i + 1} id={`cond-${x.id}-value2`} error={checked ? problems[i]?.value2 : undefined} onChange={(v) => change(x.id, { value2: v })} /> : null}
                <Button variant="ghost" size="sm" onClick={() => setDrafts((all) => all.filter((y) => y.id !== x.id))} aria-label={`Remove condition ${i + 1}`}>
                  Remove
                </Button>
              </fieldset>
            </li>
          ))}
        </ol>
        <div className="an-toolbar">
          <Button variant="secondary" onClick={add} disabled={drafts.length >= MAX_CONDITIONS}>
            Add filter
          </Button>
          <Button type="submit" variant="primary">Search</Button>
          <Button variant="ghost" onClick={clear} disabled={drafts.length === 0 && applied === null}>
            Clear
          </Button>
        </div>
        {drafts.length >= MAX_CONDITIONS ? <p className="an-notice">A search takes up to {MAX_CONDITIONS} conditions.</p> : null}
      </form>
      {applied === null ? null : result.status === "error" ? (
        <ErrorPanel title="The search could not be run" message={result.message} onRetry={result.reload} />
      ) : (
        <DataTable
          caption="Audits found"
          columns={columns}
          rows={d?.items ?? []}
          getRowId={(r) => r.auditId}
          page={d?.page ?? table.page}
          size={d?.size ?? table.size}
          total={d?.total ?? 0}
          sizeOptions={[...SIZES]}
          onChange={(next) => setTable({ page: next.page, size: next.size })}
          loading={result.status === "loading"}
          emptyState={<EmptyState title="No audits meet these conditions" />}
        />
      )}
    </AnalyticsPage>
  );
}
