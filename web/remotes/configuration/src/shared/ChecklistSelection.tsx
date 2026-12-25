import { useCan } from "@getaudits/host-contract";
import { Checkbox, SearchBox, Spinner } from "@getaudits/ui-kit";
import { AddButton, AddLayer } from "@getaudits/ui-parts/add";
import { useEffect, useState } from "react";
import AddDepartment from "../add/AddDepartment";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import { DEFAULT_DEPARTMENT_QUERY, listDepartments } from "../departments/departmentsApi";
import { listChecklists, useChecklistNames, useFormsClient, useTagCatalogue, type Named } from "./checklists";

export type ChecklistSelectionValue = { checklistIds: string[]; departmentIds: string[]; tagIds: string[] };
export const NO_CHECKLISTS: ChecklistSelectionValue = { checklistIds: [], departmentIds: [], tagIds: [] };

export const isEmptySelection = (v: ChecklistSelectionValue) =>
  v.checklistIds.length === 0 && v.departmentIds.length === 0 && v.tagIds.length === 0;

const toggle = (ids: string[], id: string, on: boolean) => (on ? [...new Set([...ids, id])] : ids.filter((x) => x !== id));

type Props = {
  legend: string;
  radioName: string;
  value: ChecklistSelectionValue;
  onChange: (value: ChecklistSelectionValue) => void;
  /** Offer "All checklists" (permission sets); associations always need a selection. */
  allowAll: boolean;
  error?: string;
};

/**
 * Checklists chosen individually, by department or by tag (FR-002-25, FR-002-41; plan A18).
 * Department and tag choices are dynamic: checklists given them later are included.
 */
export function ChecklistSelection({ legend, radioName, value, onChange, allowAll, error }: Props) {
  const [specific, setSpecific] = useState(!allowAll || !isEmptySelection(value));
  return (
    <fieldset className="ga-fieldset" aria-describedby={error ? `${radioName}-error` : undefined}>
      <legend>{legend}</legend>
      {allowAll ? (
        <>
          <label className="ga-check">
            <input
              type="radio"
              name={radioName}
              checked={!specific}
              onChange={() => {
                setSpecific(false);
                onChange(NO_CHECKLISTS);
              }}
            />{" "}
            All checklists
          </label>
          <label className="ga-check">
            <input type="radio" name={radioName} checked={specific} onChange={() => setSpecific(true)} /> Selected
            checklists
          </label>
        </>
      ) : null}
      {error ? (
        <p className="ga-field__error" id={`${radioName}-error`} role="alert">
          {error}
        </p>
      ) : null}
      {specific ? (
        <>
          <p className="ga-hint">
            A checklist is included when it is chosen, or has a chosen department or tag, now or later.
          </p>
          <SpecificChecklists value={value.checklistIds} onChange={(checklistIds) => onChange({ ...value, checklistIds })} />
          <DepartmentChoice value={value.departmentIds} onChange={(departmentIds) => onChange({ ...value, departmentIds })} />
          <TagChoice value={value.tagIds} onChange={(tagIds) => onChange({ ...value, tagIds })} />
        </>
      ) : null}
    </fieldset>
  );
}

function SpecificChecklists({ value, onChange }: { value: string[]; onChange: (ids: string[]) => void }) {
  const client = useFormsClient();
  const names = useChecklistNames(value);
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<Named[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    listChecklists(client, { search, size: 25 }, abort.signal).then(
      (page) => setResults(page.items.map((c) => ({ id: c.id, name: c.name }))),
      (err: unknown) => {
        if (isAbort(err)) return;
        const problem = problemOf(err);
        setError(
          problem.status === 403 ? "You need access to checklists to choose them one by one." : problem.message,
        );
      },
    );
    return () => abort.abort();
  }, [client, search]);
  const known = Object.fromEntries((results ?? []).map((r) => [r.id, r.name]));
  const offered = (results ?? []).filter((r) => !value.includes(r.id));
  return (
    <fieldset className="ga-fieldset">
      <legend>Specific checklists</legend>
      <SearchBox label="Search checklists" onSearch={setSearch} />
      {value.map((id) => (
        <Checkbox key={id} label={known[id] ?? names[id] ?? "Loading"} checked onChange={() => onChange(toggle(value, id, false))} />
      ))}
      {error ? <p className="ga-field__error">{error}</p> : null}
      {results === null && !error ? <Spinner label="Loading checklists" /> : null}
      {offered.map((c) => (
        <Checkbox key={c.id} label={c.name} checked={false} onChange={() => onChange(toggle(value, c.id, true))} />
      ))}
    </fieldset>
  );
}

function DepartmentChoice({ value, onChange }: { value: string[]; onChange: (ids: string[]) => void }) {
  const client = usePlatformClient();
  const [departments, setDepartments] = useState<Named[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const canAdd = useCan("department:portal:create");
  const [adding, setAdding] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    listDepartments(client, { ...DEFAULT_DEPARTMENT_QUERY, size: 100 }, abort.signal).then(
      (page) => setDepartments(page.items.map((d) => ({ id: d.id, name: d.name }))),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client]);
  return (
    <fieldset className="ga-fieldset">
      <legend>Checklists by department</legend>
      {error ? <p className="ga-field__error">{error}</p> : null}
      {departments === null && !error ? <Spinner label="Loading departments" /> : null}
      {(departments ?? []).map((d) => (
        <Checkbox key={d.id} label={d.name} checked={value.includes(d.id)} onChange={(e) => onChange(toggle(value, d.id, e.target.checked))} />
      ))}
      {departments
        ? value
            .filter((id) => !departments.some((d) => d.id === id))
            .map((id) => (
              <Checkbox
                key={id}
                label="Archived or unavailable department (kept until removed)"
                checked
                onChange={() => onChange(toggle(value, id, false))}
              />
            ))
        : null}
      {canAdd ? <AddButton label="Add department" onClick={() => setAdding(true)} /> : null}
      {adding ? (
        <AddLayer>
          <AddDepartment
            onClose={() => setAdding(false)}
            onAdded={(made) => {
              setDepartments((list) => [...(list ?? []), made]);
              onChange([...value, made.id]);
              setAdding(false);
            }}
          />
        </AddLayer>
      ) : null}
    </fieldset>
  );
}

function TagChoice({ value, onChange }: { value: string[]; onChange: (ids: string[]) => void }) {
  const { tags, error } = useTagCatalogue();
  const shown = (tags ?? []).filter((t) => t.active || value.includes(t.id));
  return (
    <fieldset className="ga-fieldset">
      <legend>Checklists by tag</legend>
      {error ? <p className="ga-field__error">{error}</p> : null}
      {tags === null && !error ? <Spinner label="Loading tags" /> : null}
      {shown.map((t) => (
        <Checkbox
          key={t.id}
          label={t.active ? t.label : `${t.label} (archived, kept until removed)`}
          checked={value.includes(t.id)}
          onChange={(e) => onChange(toggle(value, t.id, e.target.checked))}
        />
      ))}
      {tags && shown.length === 0 ? <p className="ga-hint">No tags yet. Add them on the Tags screen.</p> : null}
    </fieldset>
  );
}
