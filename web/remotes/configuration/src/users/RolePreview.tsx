import { Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort } from "../api/errors";
import { previewPolicies, type PreviewOut, type RoleOut } from "./usersApi";

const LEVEL_TEXT: Record<string, string> = {
  read: "read only",
  edit: "edit",
  full: "full",
  outside: "outside your access",
};

/** What the chosen role grants, per company (FR-002-08). Read only; nothing is saved. */
export function RolePreview({ role }: { role: RoleOut }) {
  const client = usePlatformClient();
  const [preview, setPreview] = useState<PreviewOut | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setPreview(null);
    setFailed(false);
    const ids = role.policies.map((p) => p.id).slice(0, 5);
    previewPolicies(client, ids, controller.signal).then(setPreview, (err: unknown) => {
      if (!isAbort(err)) setFailed(true);
    });
    return () => controller.abort();
  }, [client, role]);

  if (failed) return <p className="ga-hint">The access preview is not available.</p>;
  if (!preview) return <Spinner label="Loading access preview" size="sm" />;

  const lines = new Map<string, string[]>();
  for (const subject of preview.subjects) {
    for (const company of subject.companies) {
      const granted = company.rows
        .filter((r) => r.level !== "off")
        .map((r) => `${r.label} ${LEVEL_TEXT[r.level] ?? r.level}`);
      const list = lines.get(company.companyName) ?? [];
      list.push(...granted);
      lines.set(company.companyName, list);
    }
  }
  const entries = [...lines.entries()].filter(([, granted]) => granted.length > 0);
  return (
    <section aria-label="Access this role gives" className="ga-preview">
      <h3 className="ga-preview__title">Access this role gives</h3>
      {entries.length === 0 ? (
        <p>No configuration access.</p>
      ) : (
        <ul>
          {entries.map(([company, granted]) => (
            <li key={company}>
              {company}: {[...new Set(granted)].join(", ")}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
