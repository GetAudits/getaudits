import { ErrorPanel, SelectField, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { useSchedulesClient } from "../api/client";
import { problemOf } from "../api/errors";
import type { SummaryOut } from "../api/generated/schedules/types.gen";
import { loadSummary, STATUSES, type GroupBy, type OccurrenceQuery } from "../occurrences/occurrencesApi";

const GROUPS: { value: GroupBy; label: string }[] = [
  { value: "location", label: "Location" },
  { value: "checklist", label: "Checklist" },
  { value: "assignee", label: "Assignee" },
];

/** Counts by status per location, checklist or assignee for the dates and filters (FR-004-23). */
export function SummaryView({ query, version = 0 }: { query: OccurrenceQuery; version?: number }) {
  const client = useSchedulesClient();
  const [groupBy, setGroupBy] = useState<GroupBy>("location");
  const [data, setData] = useState<SummaryOut | null>(null);
  const [error, setError] = useState<{ message: string; code: string } | null>(null);
  const [tries, setTries] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    setData(null);
    loadSummary(client, query, groupBy, abort.signal).then(setData, (err: unknown) => {
      if (!abort.signal.aborted) setError(problemOf(err));
    });
    return () => abort.abort();
  }, [client, query, groupBy, tries, version]);

  const label = GROUPS.find((g) => g.value === groupBy)!.label;
  const totals = Object.fromEntries(STATUSES.map((s) => [s.key, (data?.groups ?? []).reduce((n, g) => n + (g.counts[s.key] ?? 0), 0)]));
  const all = (data?.groups ?? []).reduce((n, g) => n + g.total, 0);

  return (
    <section aria-label="Summary">
      <SelectField
        label="Group by"
        value={groupBy}
        options={GROUPS}
        onChange={(e) => setGroupBy(e.target.value as GroupBy)}
      />
      <p className="ga-field__hint">
        From {query.from} to {query.to}, with the filters above. Every status is counted. With people grouped, an occurrence
        for several assignees counts once for each.
      </p>
      {error ? (
        <ErrorPanel title="Could not load the summary" message={error.message} code={error.code} onRetry={() => setTries((n) => n + 1)} />
      ) : null}
      {!data && !error ? <Spinner label="Loading the summary" /> : null}
      {data && data.groups.length === 0 ? <p>No occurrences for these dates and filters.</p> : null}
      {data && data.groups.length > 0 ? (
        <table className="ga-schedules-wizard__counts">
          <caption>Summary by {label.toLowerCase()}</caption>
          <thead>
            <tr>
              <th scope="col">{label}</th>
              {STATUSES.map((s) => (
                <th key={s.key} scope="col">
                  {s.label}
                </th>
              ))}
              <th scope="col">Total</th>
            </tr>
          </thead>
          <tbody>
            {data.groups.map((g) => (
              <tr key={g.id}>
                <th scope="row">{g.name}</th>
                {STATUSES.map((s) => (
                  <td key={s.key}>{g.counts[s.key] ?? 0}</td>
                ))}
                <td>{g.total}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">All</th>
              {STATUSES.map((s) => (
                <td key={s.key}>{totals[s.key]}</td>
              ))}
              <td>{all}</td>
            </tr>
          </tfoot>
        </table>
      ) : null}
    </section>
  );
}
