import { useCan } from "@getaudits/host-contract";
import { Button, Checkbox, Dialog, ErrorPanel, SearchBox, Spinner, useToast } from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { isAbort, problemOf } from "../api/errors";
import { ACTIONS } from "../features";
import {
  addToDepartment,
  listChecklists,
  removeFromDepartment,
  useFormsClient,
  type ChecklistOut,
} from "../shared/checklists";
import type { DepartmentOut } from "./departmentsApi";

const PAGE = 100;

/**
 * A department's checklists (FR-002-31; plan A17). Membership is the checklist's own departments
 * in the forms module, so a checklist given this department anywhere shows here, and changes made
 * here show in the template library.
 */
export function DepartmentChecklistsDialog({ department, onClose }: { department: DepartmentOut; onClose: () => void }) {
  const client = useFormsClient();
  const toast = useToast();
  const canChange = useCan(ACTIONS.checklist.edit) && department.status === 1;
  const [members, setMembers] = useState<ChecklistOut[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    listChecklists(client, { department: department.id, size: PAGE }, abort.signal).then(
      (page) => {
        setMembers(page.items);
        setTotal(page.total);
      },
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client, department.id, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  async function remove(checklist: ChecklistOut) {
    setBusy(true);
    try {
      await removeFromDepartment(client, checklist, department.id);
      toast.show({ message: `${checklist.name} removed from ${department.name}`, tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  async function add(ids: string[]) {
    setBusy(true);
    try {
      const out = await addToDepartment(client, ids, department.id);
      const refused = out.results.filter((r) => !r.ok);
      const done = out.results.length - refused.length;
      if (done) toast.show({ message: `${done} added to ${department.name}`, tone: "success" });
      if (refused.length) {
        toast.show({ message: `${refused.length} could not be added: ${refused[0]!.message}`, tone: "error" });
      }
      setAdding(false);
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      title={`Checklists in ${department.name}`}
      onClose={onClose}
      dismissDisabled={busy}
      size="md"
      footer={
        <>
          {canChange && !adding ? (
            <Button onClick={() => setAdding(true)} disabled={busy}>
              Add checklists
            </Button>
          ) : null}
          <Button variant="primary" onClick={onClose} disabled={busy}>
            Done
          </Button>
        </>
      }
    >
      {error ? (
        <ErrorPanel
          title="Could not load checklists"
          message={error.startsWith("You do not have permission") ? "You need access to checklists to see them." : error}
          onRetry={reload}
        />
      ) : members === null ? (
        <Spinner label="Loading checklists" />
      ) : (
        <>
          <p className="ga-hint">
            {total === 0
              ? "No checklists yet. Checklists given this department later are included automatically."
              : `${total} checklist${total === 1 ? "" : "s"}. Checklists given this department later are included automatically.`}
          </p>
          <ul className="ga-card__list">
            {members.map((c) => (
              <li key={c.id} className="ga-card__item">
                <span>{c.name}</span>
                {canChange ? (
                  <Button size="sm" aria-label={`Remove ${c.name}`} disabled={busy} onClick={() => void remove(c)}>
                    Remove
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
          {total > members.length ? <p className="ga-hint">Showing the first {members.length}.</p> : null}
        </>
      )}
      {adding ? (
        <AddChecklists departmentId={department.id} busy={busy} onCancel={() => setAdding(false)} onAdd={(ids) => void add(ids)} />
      ) : null}
    </Dialog>
  );
}

type AddProps = { departmentId: string; busy: boolean; onCancel: () => void; onAdd: (ids: string[]) => void };

function AddChecklists({ departmentId, busy, onCancel, onAdd }: AddProps) {
  const client = useFormsClient();
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<ChecklistOut[] | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    listChecklists(client, { search, size: 25 }, abort.signal).then(
      (page) => setResults(page.items.filter((c) => !c.departmentIds.includes(departmentId))),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client, search, departmentId]);
  return (
    <fieldset className="ga-fieldset">
      <legend>Add checklists</legend>
      <SearchBox label="Search checklists" onSearch={setSearch} />
      {error ? <p className="ga-field__error">{error}</p> : null}
      {results === null && !error ? <Spinner label="Loading checklists" /> : null}
      {results && results.length === 0 ? <p className="ga-hint">No other checklists found.</p> : null}
      {(results ?? []).map((c) => (
        <Checkbox
          key={c.id}
          label={c.name}
          checked={chosen.includes(c.id)}
          onChange={(e) => {
            const on = e.target.checked;
            setChosen((v) => (on ? [...v, c.id] : v.filter((x) => x !== c.id)));
          }}
        />
      ))}
      <div className="ga-actions">
        <Button onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <Button variant="primary" disabled={busy || chosen.length === 0} onClick={() => onAdd(chosen)}>
          Add {chosen.length || ""} to department
        </Button>
      </div>
    </fieldset>
  );
}
