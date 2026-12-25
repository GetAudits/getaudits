import { Button, Checkbox, Dialog, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { TIER_LABEL } from "../users/usersApi";
import { LEVEL_LABEL, preview, type PolicyOut, type PreviewOut } from "./accessApi";
import { downloadCsv } from "./csv";

const MAX = 5;

export type PreviewAccessDialogProps = {
  /** Sets to compare, in the order shown. */
  policies: PolicyOut[];
  initial: string[];
  onClose: () => void;
};

/**
 * Side-by-side access of up to five permission sets (FR-002-26 to 28). Levels above the viewer's
 * own access come back as "outside" and are never shown. Downloads as CSV.
 */
export function PreviewAccessDialog({ policies, initial, onClose }: PreviewAccessDialogProps) {
  const client = usePlatformClient();
  const [chosen, setChosen] = useState<string[]>(initial.slice(0, MAX));
  const [result, setResult] = useState<PreviewOut | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);

  useEffect(() => {
    if (chosen.length === 0) {
      setResult({ subjects: [] });
      return;
    }
    const controller = new AbortController();
    setResult(null);
    setError(null);
    preview(client, { policyIds: chosen }, controller.signal).then(setResult, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [client, chosen]);

  function csv(): void {
    const rows: string[][] = [];
    for (const s of result?.subjects ?? []) {
      for (const c of s.companies) {
        for (const r of c.rows) rows.push([s.name, TIER_LABEL[s.licenceType] ?? s.licenceType, c.companyName, r.label, LEVEL_LABEL[r.level] ?? r.level]);
      }
    }
    downloadCsv("access-preview.csv", ["Set", "Licence", "Company", "Feature", "Access"], rows);
  }

  return (
    <Dialog
      open
      title="Preview access"
      onClose={onClose}
      size="lg"
      footer={
        <>
          <Button onClick={csv} disabled={!result || result.subjects.length === 0}>
            Download CSV
          </Button>
          <Button variant="primary" onClick={onClose}>
            Close
          </Button>
        </>
      }
    >
      <fieldset className="ga-fieldset">
        <legend>Sets to compare (up to {MAX})</legend>
        {policies.map((p) => (
          <Checkbox
            key={p.id}
            label={p.name}
            checked={chosen.includes(p.id)}
            disabled={!chosen.includes(p.id) && chosen.length >= MAX}
            onChange={(e) => {
              const on = e.target.checked;
              setChosen((c) => (on ? [...c, p.id] : c.filter((id) => id !== p.id)));
            }}
          />
        ))}
      </fieldset>
      {error ? (
        <ErrorPanel title="Could not load the preview" message={error.message} />
      ) : result === null ? (
        <Spinner label="Loading preview" />
      ) : (
        result.subjects.map((s) => (
          <section key={s.id} className="ga-preview" aria-label={s.name}>
            <h3 className="ga-preview__title">
              {s.name} ({TIER_LABEL[s.licenceType] ?? s.licenceType})
            </h3>
            {s.companies.map((c) => (
              <table key={c.companyId} className="ga-table">
                <caption>{c.companyName}</caption>
                <thead>
                  <tr>
                    <th scope="col">Feature</th>
                    <th scope="col">Access</th>
                  </tr>
                </thead>
                <tbody>
                  {c.rows.map((r) => (
                    <tr key={r.feature}>
                      <th scope="row">{r.label}</th>
                      <td>{LEVEL_LABEL[r.level] ?? r.level}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ))}
          </section>
        ))
      )}
    </Dialog>
  );
}
