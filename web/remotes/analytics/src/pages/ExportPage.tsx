import { useCan, useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, SelectField, Spinner, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { analyticsFetch } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { ExportView } from "../api/generated/analytics/types.gen";
import { ANALYTICS } from "../features";
import { useFilters } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { saveCsv } from "../shared/download";
import { useChoiceParam } from "../shared/pageParams";
import { useResource } from "../shared/useResource";

export const EXPORT_TYPES = ["audits", "answers", "actions", "incidents"] as const;
type ExportType = (typeof EXPORT_TYPES)[number];
const TYPE_LABELS: Record<ExportType, string> = {
  audits: "Audit results",
  answers: "Answers",
  actions: "Actions",
  incidents: "Incidents",
};

const cell = (v: unknown): string => (v === null || v === undefined ? "" : String(v));

/** Choose a report type, View the first 100 rows, Export the whole filter as CSV (FR-007-23, 24). */
export function ExportPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const toast = useToast();
  const canExport = useCan(ANALYTICS.export);
  const { query } = useFilters();
  const [type, setType] = useChoiceParam("type", EXPORT_TYPES, "audits");
  const [viewed, setViewed] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [tooLarge, setTooLarge] = useState<string | null>(null);

  const q = query({ type });
  const result = useResource<ExportView | null>(
    (signal) => (viewed === q ? analyticsFetch<ExportView>(apiClient, "/export", { query: q, signal }) : Promise.resolve(null)),
    viewed === q ? q : "",
  );
  // Rows from an earlier choice are never shown under the new one.
  const d = result.data && viewed === q ? result.data : null;

  async function exportCsv() {
    setExporting(true);
    setTooLarge(null);
    try {
      await saveCsv(apiClient, "/export/csv", q, `${type}-export.csv`);
      toast.show({ tone: "success", message: `${TYPE_LABELS[type]} exported.` });
    } catch (error) {
      if (error instanceof ApiFailure && error.problem.code === "export_too_large") setTooLarge(error.problem.message);
      else toast.show({ tone: "error", message: error instanceof ApiFailure ? error.problem.message : "The export failed. Try again." });
    } finally {
      setExporting(false);
    }
  }

  return (
    <AnalyticsPage
      root={root}
      title="Export"
      description="View the first 100 rows, or export every row for the filters as a CSV file (up to 50,000)."
    >
      <div className="an-toolbar">
        <SelectField
          label="Report type"
          value={type}
          options={EXPORT_TYPES.map((t) => ({ value: t, label: TYPE_LABELS[t] }))}
          onChange={(e) => {
            setType(e.target.value as ExportType);
            setTooLarge(null);
          }}
        />
        <Button onClick={() => (viewed === q ? result.reload() : setViewed(q))}>View</Button>
        {canExport ? (
          <Button variant="primary" onClick={exportCsv} loading={exporting}>
            Export
          </Button>
        ) : null}
      </div>
      {canExport ? null : <p className="an-notice">Exporting needs a Full licence. Ask an administrator.</p>}
      {tooLarge ? (
        <p className="an-notice" role="alert">
          {tooLarge}
        </p>
      ) : null}
      {viewed !== q ? (
        <EmptyState title="Press View to see the first rows" />
      ) : result.status === "error" ? (
        <ErrorPanel title="The rows could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading the rows" />
      ) : d.rows.length === 0 ? (
        <EmptyState title="No rows for these filters" />
      ) : (
        <>
          <p>
            Showing {d.rows.length} of {d.total.toLocaleString("en-GB")} rows.
          </p>
          <div className="an-table-wrap">
            <table className="ga-table">
              <caption className="ga-visually-hidden">{TYPE_LABELS[type]}: first rows</caption>
              <thead>
                <tr>
                  {d.columns.map((c) => (
                    <th key={c.key} scope="col">
                      {c.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {d.rows.map((row, i) => (
                  // Rows come in a fixed order, are read only and have no id, so the index is their key.
                  <tr key={i}>
                    {d.columns.map((c) => (
                      <td key={c.key}>{cell((row as Record<string, unknown>)[c.key])}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </AnalyticsPage>
  );
}
