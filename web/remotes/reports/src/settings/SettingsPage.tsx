import { useCan } from "@getaudits/host-contract";
import { Button, ErrorPanel, PageHeader, SelectField, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { useFormsClient, useReportsClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import type { SettingsOut } from "../api/generated/reports/types.gen";
import { REPORTS } from "../features";
import { SettingsEditor } from "./SettingsEditor";
import { checklistOverrides, publishedChecklists, type Named } from "./settingsApi";

const ALL = "";

/** Report settings: the tenant's, and any checklist's own (FR-006-27). */
export function SettingsPage() {
  const reports = useReportsClient();
  const forms = useFormsClient();
  const canEdit = useCan(REPORTS.edit);
  const canArchive = useCan(REPORTS.archive);
  const [overrides, setOverrides] = useState<SettingsOut[] | null>(null);
  const [checklists, setChecklists] = useState<Named[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [selected, setSelected] = useState(ALL);
  const [adding, setAdding] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    Promise.all([checklistOverrides(reports, controller.signal), publishedChecklists(forms, controller.signal)]).then(
      ([o, c]) => {
        setOverrides(o);
        setChecklists(c);
      },
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [reports, forms, version]);

  if (error) {
    return (
      <>
        <PageHeader title="Report settings" />
        <ErrorPanel message={error.message} code={error.code} onRetry={() => setVersion((n) => n + 1)} />
      </>
    );
  }
  if (!overrides) return <Spinner label="Loading report settings" />;

  const names = new Map((checklists ?? []).map((c) => [c.id, c.name]));
  const nameOf = (id: string) => names.get(id) ?? `Checklist ${id.slice(0, 8)}`;
  const overridden = new Set(overrides.map((o) => o.checklistId!));
  const addable = (checklists ?? []).filter((c) => !overridden.has(c.id));
  const scopes = [
    { value: ALL, label: "All checklists" },
    ...overrides.map((o) => ({ value: o.checklistId!, label: nameOf(o.checklistId!) })),
    ...(selected && !overridden.has(selected) ? [{ value: selected, label: nameOf(selected) }] : []),
  ];

  return (
    <>
      <PageHeader
        title="Report settings"
        description="Choose what reports show and in what order. A checklist's own settings replace the settings for all checklists."
      />
      <div className="ga-reports-settings__scope">
        <SelectField
          label="Settings for"
          value={selected}
          options={scopes}
          onChange={(e) => setSelected(e.currentTarget.value)}
        />
        {canEdit && addable.length ? (
          <div className="ga-reports-settings__add">
            <SelectField
              label="Add settings for a checklist"
              value={adding}
              placeholder="Choose a checklist"
              options={addable.map((c) => ({ value: c.id, label: c.name }))}
              onChange={(e) => setAdding(e.currentTarget.value)}
            />
            <Button
              disabled={!adding}
              onClick={() => {
                setSelected(adding);
                setAdding("");
              }}
            >
              Add
            </Button>
          </div>
        ) : null}
      </div>
      <SettingsEditor
        key={selected || "all"}
        checklistId={selected || null}
        checklistName={selected ? nameOf(selected) : undefined}
        canEdit={canEdit}
        canArchive={canArchive}
        onChanged={() => setVersion((n) => n + 1)}
      />
    </>
  );
}
