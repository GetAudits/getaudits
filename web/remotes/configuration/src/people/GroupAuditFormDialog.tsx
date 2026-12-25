import { Button, Dialog, FormErrors, SearchBox, Spinner, TextField } from "@getaudits/ui-kit";
import { ReorderList } from "@getaudits/ui-parts/reorder";
import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { isAbort, problemOf } from "../api/errors";
import { LocationPicker } from "../access/DataPickers";
import { listChecklists, useFormsClient } from "../shared/checklists";
import type { GroupAuditIn, GroupAuditOut } from "./peopleApi";

export const MIN_CHECKLISTS = 2;
export const MAX_CHECKLISTS = 10;

type Chosen = { id: string; name: string; available: boolean };

type Props = {
  group?: GroupAuditOut;
  onClose: () => void;
  onSave: (body: GroupAuditIn) => Promise<void>;
};

/**
 * Add or edit a group audit: a name, an ordered set of 2 to 10 published checklists and
 * optional locations (FR-009-27). Only checklists available for audits can be added.
 */
export function GroupAuditFormDialog({ group, onClose, onSave }: Props) {
  const forms = useFormsClient();
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const formId = `group-form-${ids}`;
  const [name, setName] = useState(group?.name ?? "");
  const [chosen, setChosen] = useState<Chosen[]>(
    group?.checklists.map((c) => ({ id: c.id, name: c.name, available: c.available })) ?? [],
  );
  const [locationIds, setLocationIds] = useState<string[]>(group?.locationIds ?? []);
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<{ id: string; name: string }[] | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [nameError, setNameError] = useState<string | undefined>();
  const [checklistError, setChecklistError] = useState<string | undefined>();
  const [errors, setErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);
  const ignoreNames = useCallback(() => undefined, []);

  useEffect(() => {
    const abort = new AbortController();
    setSearchError(null);
    listChecklists(forms, { search, size: 25 }, abort.signal).then(
      (page) =>
        setResults(
          page.items
            .filter((c) => !c.archived && c.inUse && c.publishedVersion !== null)
            .map((c) => ({ id: c.id, name: c.name })),
        ),
      (err: unknown) => {
        if (!isAbort(err)) setSearchError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [forms, search]);

  const move = (from: number, to: number) =>
    setChosen((list) => {
      const next = [...list];
      const [item] = next.splice(from, 1);
      next.splice(to, 0, item!);
      return next;
    });

  async function submit(e: FormEvent) {
    e.preventDefault();
    const nameMissing = !name.trim();
    const tooFew = chosen.length < MIN_CHECKLISTS;
    setNameError(nameMissing ? "Enter a name" : undefined);
    setChecklistError(tooFew ? `Add at least ${MIN_CHECKLISTS} checklists` : undefined);
    if (nameMissing || tooFew) return;
    setErrors([]);
    setSaving(true);
    try {
      await onSave({ name: name.trim(), checklistIds: chosen.map((c) => c.id), locationIds });
    } catch (err) {
      const problem = problemOf(err);
      const field = (problem.details as { field?: string } | undefined)?.field;
      if (problem.code === "name_taken" || problem.fieldErrors.name) setNameError(problem.fieldErrors.name ?? problem.message);
      else if (field === "checklistIds" || problem.fieldErrors.checklistIds)
        setChecklistError(problem.fieldErrors.checklistIds ?? problem.message);
      else setErrors([{ message: problem.message }]);
      setSaving(false);
    }
  }

  const full = chosen.length >= MAX_CHECKLISTS;
  const offered = (results ?? []).filter((r) => !chosen.some((c) => c.id === r.id));
  // The Add or Remove button pressed leaves the page, so focus moves to the next one of its
  // kind, or to the search box when none is left (CodeAnt on #419).
  const checklistsRef = useRef<HTMLFieldSetElement>(null);
  const focusAfter = useRef<string | null>(null);
  useEffect(() => {
    const label = focusAfter.current;
    if (label === null) return;
    focusAfter.current = null;
    const root = checklistsRef.current;
    const button = [...(root?.querySelectorAll("button") ?? [])].find((b) => b.getAttribute("aria-label") === label);
    (button ?? root?.querySelector<HTMLInputElement>('input[type="search"]'))?.focus();
  }, [chosen]);

  function remove(index: number) {
    const next = chosen[index + 1] ?? chosen[index - 1];
    focusAfter.current = next ? `Remove ${next.name}` : "";
    setChosen((list) => list.filter((_, i) => i !== index));
  }

  function add(c: { id: string; name: string }) {
    const at = offered.findIndex((o) => o.id === c.id);
    const next = offered[at + 1] ?? offered[at - 1];
    focusAfter.current = next && chosen.length + 1 < MAX_CHECKLISTS ? `Add ${next.name}` : "";
    setChosen((list) => [...list, { ...c, available: true }]);
  }
  return (
    <Dialog
      open
      title={group ? `Edit ${group.name}` : "Add group audit"}
      onClose={onClose}
      dismissDisabled={saving}
      size="lg"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            {group ? "Save changes" : "Create group audit"}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={errors} />
        <TextField label="Name" required maxLength={100} value={name} error={nameError} onChange={(e) => setName(e.target.value)} />
        <fieldset className="ga-fieldset" ref={checklistsRef}>
          <legend>Checklists, in order</legend>
          <p className="ga-hint">
            {MIN_CHECKLISTS} to {MAX_CHECKLISTS} published checklists. Starting the group starts one audit for each.
          </p>
          {checklistError ? (
            <p className="ga-field__error" role="alert">
              {checklistError}
            </p>
          ) : null}
          {chosen.length ? (
            <ReorderList
              label="Checklists in this group"
              items={chosen}
              getKey={(c) => c.id}
              getLabel={(c) => c.name}
              onMove={move}
              renderItem={(c, index) => (
                <>
                  <span>
                    {c.name}
                    {c.available ? null : " (no longer available for audits)"}
                  </span>{" "}
                  <Button
                    size="sm"
                    aria-label={`Remove ${c.name}`}
                    onClick={() => remove(index)}
                  >
                    Remove
                  </Button>
                </>
              )}
            />
          ) : (
            <p>No checklists added yet.</p>
          )}
          <SearchBox label="Search published checklists" onSearch={setSearch} />
          {searchError ? <p className="ga-field__error">{searchError}</p> : null}
          {results === null && !searchError ? <Spinner label="Loading checklists" /> : null}
          {results !== null && offered.length === 0 ? <p>No more published checklists match.</p> : null}
          <ul aria-label="Published checklists">
            {offered.map((c) => (
              <li key={c.id}>
                {c.name}{" "}
                <Button
                  size="sm"
                  aria-label={`Add ${c.name}`}
                  disabled={full}
                  onClick={() => add(c)}
                >
                  Add
                </Button>
              </li>
            ))}
          </ul>
          {full ? <p className="ga-hint">A group holds at most {MAX_CHECKLISTS} checklists.</p> : null}
        </fieldset>
        <LocationPicker radioName={`locations-${ids}`} value={locationIds} onChange={setLocationIds} onNames={ignoreNames} />
      </form>
    </Dialog>
  );
}
