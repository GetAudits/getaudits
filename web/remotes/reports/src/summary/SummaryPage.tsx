import { useHost } from "@getaudits/host-contract";
import { Button, ErrorPanel, NARROW_QUERY, PageHeader, SelectField, Spinner, TextField, useMediaQuery, useToast } from "@getaudits/ui-kit";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { usePlatformClient, useReportsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { lookupsApiPlatformLookupsGet } from "../api/generated/platform/sdk.gen";
import {
  actionsSummaryApiReportsSummariesActionsGet,
  auditsSummaryApiReportsSummariesAuditsGet,
  summaryOptionsApiReportsSummariesOptionsGet,
} from "../api/generated/reports/sdk.gen";
import type {
  ActionsSummaryApiReportsSummariesActionsGetData,
  ActionSummary,
  AuditSummary,
  SummaryOptions,
} from "../api/generated/reports/types.gen";
import { downloadFrom, queryOf } from "../shared/download";
import { Tabs } from "@getaudits/ui-kit";

type Kind = "audits" | "actions";
type ActionsQuery = NonNullable<ActionsSummaryApiReportsSummariesActionsGetData["query"]>;
type Filters = {
  checklistId: string;
  companyId: string;
  locationId: string;
  departmentId: string;
  from: string;
  to: string;
  status: string;
  priority: string;
};
const EMPTY: Filters = { checklistId: "", companyId: "", locationId: "", departmentId: "", from: "", to: "", status: "", priority: "" };

const STATUSES = [
  { value: "open", label: "Open" },
  { value: "in_progress", label: "In progress" },
  { value: "submitted", label: "Submitted" },
  { value: "rejected", label: "Rejected" },
  { value: "closed", label: "Closed" },
];
const STATUS_LABEL = Object.fromEntries(STATUSES.map((s) => [s.value, s.label])) as Record<string, string>;

const pct = (v: number | null | undefined) => (v == null ? "Not scored" : `${v}%`);

/** Summary reports for audits and actions, with CSV and PDF downloads (FR-006-28). */
export function SummaryPage() {
  const reports = useReportsClient();
  const platform = usePlatformClient();
  const { apiClient } = useHost();
  const toast = useToast();
  const [kind, setKind] = useState<Kind>("audits");
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [applied, setApplied] = useState<Filters>(EMPTY);
  const [options, setOptions] = useState<SummaryOptions | null>(null);
  const [departments, setDepartments] = useState<Record<string, string>>({});
  const [audits, setAudits] = useState<AuditSummary | null>(null);
  const [actions, setActions] = useState<ActionSummary | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [downloading, setDownloading] = useState<"csv" | "pdf" | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    unwrap(summaryOptionsApiReportsSummariesOptionsGet({ client: reports, signal: controller.signal })).then(setOptions, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    unwrap(lookupsApiPlatformLookupsGet({ client: platform, signal: controller.signal, query: { kinds: "departments" } })).then(
      (l) => setDepartments(Object.fromEntries((l.departments ?? []).map((d) => [d.id, d.name]))),
      () => undefined,
    );
    return () => controller.abort();
  }, [reports, platform]);

  const query = useMemo((): ActionsQuery => {
    const base = {
      checklistId: applied.checklistId || undefined,
      companyId: applied.companyId || undefined,
      locationId: applied.locationId || undefined,
      departmentId: applied.departmentId || undefined,
      from: applied.from || undefined,
      to: applied.to || undefined,
    };
    return kind === "actions" ? { ...base, status: applied.status || undefined, priority: applied.priority || undefined } : base;
  }, [applied, kind]);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    const done = (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    };
    if (kind === "audits") {
      setAudits(null);
      unwrap(auditsSummaryApiReportsSummariesAuditsGet({ client: reports, signal: controller.signal, query })).then(setAudits, done);
    } else {
      setActions(null);
      unwrap(
        actionsSummaryApiReportsSummariesActionsGet({
          client: reports,
          signal: controller.signal,
          query,
        }),
      ).then(setActions, done);
    }
    return () => controller.abort();
  }, [reports, kind, query, attempt]);

  const dateProblem = filters.from && filters.to && filters.from > filters.to ? "The end date is before the start date." : "";
  const set = (patch: Partial<Filters>) => setFilters((f) => ({ ...f, ...patch }));

  async function download(format: "csv" | "pdf") {
    setDownloading(format);
    try {
      await downloadFrom(apiClient, `/api/reports/summaries/${kind}/${format}${queryOf(query)}`, `${kind === "audits" ? "audit" : "action"}-summary.${format}`);
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setDownloading(null);
    }
  }

  // On a phone the filters open from a button, so the numbers come first.
  const phone = useMediaQuery(NARROW_QUERY);
  const [filtering, setFiltering] = useState(false);
  const inUse = Object.values(applied).filter(Boolean).length;
  const companies = options?.companies ?? [];
  const locations = (options?.locations ?? []).filter((l) => !filters.companyId || l.companyId === filters.companyId);

  return (
    <>
      <PageHeader
        title="Summary reports"
        actions={
          <>
            <Button onClick={() => void download("csv")} loading={downloading === "csv"} disabled={downloading !== null}>
              Download CSV
            </Button>
            <Button onClick={() => void download("pdf")} loading={downloading === "pdf"} disabled={downloading !== null}>
              Download PDF
            </Button>
          </>
        }
      />
      <Tabs
        label="Summary"
        idPrefix="ga-summary"
        tabs={[
          { key: "audits", label: "Audits" },
          { key: "actions", label: "Actions" },
        ]}
        value={kind}
        onChange={setKind}
      />
      <div id="ga-summary-panel" role="tabpanel" aria-labelledby={`ga-summary-tab-${kind}`}>
        {phone ? (
          <Button className="ga-reports-filters__open" aria-expanded={filtering} aria-controls="ga-summary-filters" onClick={() => setFiltering((on) => !on)}>
            {inUse ? `Filters (${inUse} in use)` : "Filters"}
          </Button>
        ) : null}
        <form
          id="ga-summary-filters"
          hidden={phone && !filtering}
          className="ga-reports-filters"
          aria-label="Filters"
          onSubmit={(e) => {
            e.preventDefault();
            if (dateProblem) return;
            setApplied(filters);
            setFiltering(false);
          }}
        >
          <SelectField label="Checklist" value={filters.checklistId} placeholder="All checklists" options={(options?.checklists ?? []).map((c) => ({ value: c.id, label: c.name }))} onChange={(e) => set({ checklistId: e.currentTarget.value })} />
          <SelectField label="Company" value={filters.companyId} placeholder="All companies" options={companies.map((c) => ({ value: c.id, label: c.name }))} onChange={(e) => set({ companyId: e.currentTarget.value, locationId: "" })} />
          <SelectField label="Location" value={filters.locationId} placeholder="All locations" options={locations.map((l) => ({ value: l.id, label: l.name }))} onChange={(e) => set({ locationId: e.currentTarget.value })} />
          <SelectField
            label="Department"
            value={filters.departmentId}
            placeholder="All departments"
            options={(options?.departmentIds ?? []).map((id) => ({ value: id, label: departments[id] ?? `Department ${id.slice(0, 8)}` }))}
            onChange={(e) => set({ departmentId: e.currentTarget.value })}
          />
          <TextField type="date" label={kind === "actions" ? "Due from" : "From"} value={filters.from} onChange={(e) => set({ from: e.currentTarget.value })} />
          <TextField type="date" label={kind === "actions" ? "Due to" : "To"} value={filters.to} error={dateProblem || undefined} onChange={(e) => set({ to: e.currentTarget.value })} />
          {kind === "actions" ? (
            <>
              <SelectField label="Status" value={filters.status} placeholder="All statuses" options={STATUSES} onChange={(e) => set({ status: e.currentTarget.value })} />
              <SelectField label="Priority" value={filters.priority} placeholder="All priorities" options={(options?.priorities ?? []).map((p) => ({ value: p, label: p }))} onChange={(e) => set({ priority: e.currentTarget.value })} />
            </>
          ) : null}
          <div className="ga-reports-filters__buttons">
            <Button type="submit" variant="primary">
              Apply
            </Button>
            <Button
              onClick={() => {
                setFilters(EMPTY);
                setApplied(EMPTY);
              }}
            >
              Clear filters
            </Button>
          </div>
        </form>
        {error ? (
          <ErrorPanel title="The summary could not be loaded" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
        ) : kind === "audits" ? (
          audits ? <AuditsView s={audits} /> : <Spinner label="Loading the audit summary" />
        ) : actions ? (
          <ActionsView s={actions} />
        ) : (
          <Spinner label="Loading the action summary" />
        )}
      </div>
    </>
  );
}

function Totals({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="ga-reports-totals">
      {items.map(([label, value]) => (
        <div key={label} className="ga-reports-totals__item">
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Table({ caption, headers, rows }: { caption: string; headers: string[]; rows: ReactNode[][] }) {
  return (
    <section className="ga-reports-block" aria-label={caption}>
      <h2>{caption}</h2>
      {rows.length ? (
        <table className="ga-report__table">
          <caption className="ga-visually-hidden">{caption}</caption>
          <thead>
            <tr>
              {headers.map((h) => (
                <th key={h} scope="col">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                {r.map((c, j) => (
                  <td key={j}>{c}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p>None for these filters.</p>
      )}
    </section>
  );
}

function AuditsView({ s }: { s: AuditSummary }) {
  return (
    <>
      <Totals items={[["Audits", s.total], ["Average score", pct(s.averagePercentage)]]} />
      <Table caption="Scores by location" headers={["Location", "Audits", "Average"]} rows={s.byLocation.map((g) => [g.name, g.count, pct(g.averagePercentage)])} />
      <Table caption="Scores by checklist" headers={["Checklist", "Audits", "Average"]} rows={s.byChecklist.map((g) => [g.name, g.count, pct(g.averagePercentage)])} />
      <Table caption="Most failed questions" headers={["Question", "Checklist", "Failed"]} rows={s.topFailed.map((q) => [q.text, q.checklistName, q.count])} />
    </>
  );
}

function ActionsView({ s }: { s: ActionSummary }) {
  return (
    <>
      <Totals items={[["Actions", s.total], ["Overdue", s.overdue]]} />
      <Table caption="Actions by status" headers={["Status", "Actions"]} rows={s.byStatus.map((c) => [STATUS_LABEL[c.key] ?? c.key, c.count])} />
      <Table caption="Actions by priority" headers={["Priority", "Actions"]} rows={s.byPriority.map((c) => [c.key || "None", c.count])} />
      <Table caption="Actions by location" headers={["Location", "Actions", "Overdue"]} rows={s.byLocation.map((g) => [g.name, g.count, g.overdue])} />
    </>
  );
}
