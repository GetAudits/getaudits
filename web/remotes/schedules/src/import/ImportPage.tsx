import { useCan, useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, PageHeader, SettingsSection, Spinner, Status, useToast } from "@getaudits/ui-kit";
import { useId, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useFormsClient, usePlatformClient, useSchedulesClient, type SchedulesClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { importSchedulesApiSchedulesSchedulesImportPost } from "../api/generated/schedules/sdk.gen";
import type { ImportOut, ScheduleIn } from "../api/generated/schedules/types.gen";
import { ACTIONS } from "../features";
import { loadLists } from "../wizard/wizardApi";
import type { Lists } from "../wizard/wizardModel";
import { buildRow, companiesIn, readRows, templateCsv, type BuiltRow } from "./importModel";

const TEMPLATE_HREF = `data:text/csv;charset=utf-8,${encodeURIComponent(templateCsv())}`;

function importSchedules(client: SchedulesClient, rows: ScheduleIn[]): Promise<ImportOut> {
  return unwrap(importSchedulesApiSchedulesSchedulesImportPost({ client, body: { rows } }));
}

type RowError = { row: number; message: string };

function serverRowErrors(details: unknown): RowError[] {
  const rows = (details as { rows?: unknown } | null)?.rows;
  if (!Array.isArray(rows)) return [];
  return rows.flatMap((r) =>
    typeof r?.row === "number" && typeof r?.message === "string" ? [{ row: r.row, message: r.message }] : [],
  );
}

const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

/** Import schedules from the CSV template: every row is checked before anything is sent (FR-004-26). */
export function ImportPage({ root }: { root: string }) {
  const allowed = useCan(ACTIONS.create);
  const host = useHost();
  const schedules = useSchedulesClient();
  const platform = usePlatformClient();
  const forms = useFormsClient();
  const toast = useToast();
  const navigate = useNavigate();
  const inputId = useId();
  const [reading, setReading] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [rows, setRows] = useState<BuiltRow[] | null>(null);
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);

  if (!allowed) {
    return (
      <EmptyState
        title="You cannot import schedules"
        description="Ask an administrator for access."
        action={<Link data-back to={root}>Back to schedules</Link>}
      />
    );
  }

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    setRows(null);
    setFileError(null);
    setImportError(null);
    if (!file) return;
    setReading(true);
    try {
      const read = readRows(await file.text());
      if ("error" in read) {
        setFileError(read.error);
        return;
      }
      const abort = new AbortController();
      const lists: Record<string, Lists> = {};
      for (const company of companiesIn(read.rows, host.companies)) {
        lists[company.id] = await loadLists({ platform, forms }, company.id, abort.signal);
      }
      const context = { companies: host.companies, lists };
      setRows(read.rows.map((raw, i) => buildRow(raw, i + 1, context)));
    } catch (err) {
      setFileError(problemOf(err).message);
    } finally {
      setReading(false);
    }
  }

  async function submit() {
    if (!rows) return;
    setImporting(true);
    setImportError(null);
    try {
      const done = await importSchedules(schedules, rows.map((r) => r.body!));
      toast.show({ message: `${plural(done.created, "schedule")} imported`, tone: "success" });
      navigate(root);
    } catch (err) {
      const problem = problemOf(err);
      const byRow = serverRowErrors(problem.details);
      if (byRow.length > 0) {
        setRows(rows.map((r) => ({ ...r, errors: byRow.filter((e) => e.row === r.number).map((e) => e.message) })));
      }
      setImportError(problem.message);
      setImporting(false);
    }
  }

  const bad = rows?.filter((r) => r.errors.length > 0).length ?? 0;
  const ready = rows !== null && rows.length > 0 && bad === 0;

  return (
    <section className="ga-schedules-import">
      <PageHeader
        title="Import schedules"
        description="Fill in the template, one schedule per row, then choose the file. Separate several values in one cell with a semicolon."
        actions={
          <a className="ga-button ga-button--secondary" href={TEMPLATE_HREF} download="schedules-template.csv">
            Download template
          </a>
        }
      />
      <SettingsSection title="Your file" help="A CSV file made from the template.">
      <div className="ga-schedules-import__file">
        <label htmlFor={inputId}>CSV file</label>
        <input id={inputId} type="file" accept=".csv,text/csv" onChange={choose} disabled={reading || importing} />
      </div>
      </SettingsSection>
      {reading ? <Spinner label="Checking the file" /> : null}
      {fileError ? <ErrorPanel title="The file cannot be imported" message={fileError} /> : null}
      {importError ? <ErrorPanel title="Nothing was imported" message={importError} /> : null}
      {rows ? (
        <>
        <SettingsSection title="Check" help="Nothing is imported until every row is ready.">
          {bad > 0 ? (
            <p className="ga-schedules-import__summary">
              {bad} of {rows.length} rows have problems. Fix the file and choose it again; nothing is imported until
              every row is ready.
            </p>
          ) : (
            <p className="ga-schedules-import__summary">All {plural(rows.length, "row")} are ready to import.</p>
          )}
          <div className="ga-schedules-import__rows">
            <table className="ga-table">
              <caption>Rows in the file</caption>
              <thead>
                <tr>
                  <th scope="col">Row</th>
                  <th scope="col">Title</th>
                  <th scope="col">Company</th>
                  <th scope="col">Locations</th>
                  <th scope="col">Checklists</th>
                  <th scope="col">Result</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.number}>
                    <th scope="row">{r.number}</th>
                    <td>{r.raw.title || "(suggested on import)"}</td>
                    <td>{r.raw.company_code}</td>
                    <td>{r.raw.location_codes}</td>
                    <td>{r.raw.checklist_names}</td>
                    <td>
                      {r.errors.length === 0 ? (
                        <Status tone="ok">Ready</Status>
                      ) : (
                        <>
                        <Status tone="bad">Fix needed</Status>
                        <ul className="ga-schedules-import__errors">
                          {r.errors.map((e) => (
                            <li key={e}>{e}</li>
                          ))}
                        </ul>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SettingsSection>
          {ready ? (
            <div className="ga-save-bar">
              <Button variant="primary" loading={importing} onClick={submit}>
                Import {plural(rows.length, "schedule")}
              </Button>
              <Link className="ga-button ga-button--ghost" to={root}>Cancel</Link>
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
