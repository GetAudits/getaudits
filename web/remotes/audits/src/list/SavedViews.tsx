import { Button, Checkbox, ConfirmDialog, Dialog, SelectField, TextField, useToast } from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { useAuditsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import {
  archiveViewApiAuditsViewsViewIdArchivePost,
  createViewApiAuditsViewsPost,
  listViewsApiAuditsViewsGet,
  updateViewApiAuditsViewsViewIdPut,
} from "../api/generated/audits/sdk.gen";
import type { ViewOut } from "../api/generated/audits/types.gen";

export type SavedViewsProps<Q extends Record<string, unknown>> = {
  /** The list the views belong to, for example "audits". */
  list: string;
  /** What a view keeps right now: filters, columns and sort. */
  current: Q;
  /** Applies a chosen view's query. */
  onApply: (query: Partial<Q>) => void;
};

/**
 * Saved views for the audits list (FR-006-29; plan A23, as in the actions module): pick one of
 * your own or a shared view, save the current filters, columns and sort as a new view, update or
 * delete your own. Shared views from others can be applied but not changed; the service checks
 * ownership again.
 */
export function SavedViews<Q extends Record<string, unknown>>({ list, current, onApply }: SavedViewsProps<Q>) {
  const client = useAuditsClient();
  const toast = useToast();
  // On a phone the row shows once there is a view to choose or a change to save (029).
  const [first] = useState(() => JSON.stringify(current));
  const [views, setViews] = useState<ViewOut[]>([]);
  const [chosen, setChosen] = useState("");
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const [shared, setShared] = useState(false);
  const [nameError, setNameError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(
    (signal?: AbortSignal) =>
      unwrap(listViewsApiAuditsViewsGet({ client, signal, query: { list } })).then(setViews, (err: unknown) => {
        if (!isAbort(err)) toast.show({ tone: "error", message: `Could not load saved views. ${problemOf(err).message}` });
      }),
    [client, list, toast],
  );

  useEffect(() => {
    const abort = new AbortController();
    void load(abort.signal);
    return () => abort.abort();
  }, [load]);

  const view = views.find((v) => v.id === chosen);

  const choose = (id: string) => {
    setChosen(id);
    const picked = views.find((v) => v.id === id);
    if (picked) onApply(picked.query as Partial<Q>);
  };

  const openSave = () => {
    setName("");
    setShared(false);
    setNameError(undefined);
    setSaving(true);
  };

  const save = async () => {
    const trimmed = name.trim();
    if (!trimmed) {
      setNameError("Enter a name for the view.");
      return;
    }
    setBusy(true);
    try {
      const out = await unwrap(createViewApiAuditsViewsPost({ client, body: { list, name: trimmed, query: current, shared } }));
      setSaving(false);
      await load();
      setChosen(out.id);
      toast.show({ tone: "success", message: `View "${out.name}" saved` });
    } catch (err) {
      const problem = problemOf(err);
      setNameError(problem.fieldErrors.name ?? problem.message);
    } finally {
      setBusy(false);
    }
  };

  const update = async () => {
    if (!view) return;
    setBusy(true);
    try {
      await unwrap(
        updateViewApiAuditsViewsViewIdPut({
          client,
          path: { view_id: view.id },
          body: { name: view.name, query: current, shared: view.shared },
        }),
      );
      await load();
      toast.show({ tone: "success", message: `View "${view.name}" updated` });
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!view) return;
    setBusy(true);
    try {
      await unwrap(archiveViewApiAuditsViewsViewIdArchivePost({ client, path: { view_id: view.id } }));
      setDeleting(false);
      setChosen("");
      await load();
      toast.show({ tone: "success", message: `View "${view.name}" deleted` });
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="ga-audits-views ga-saved-views" data-idle={views.length === 0 && JSON.stringify(current) === first} role="group" aria-label="Saved views">
      <SelectField
        label="Saved view"
        placeholder="No saved view"
        value={chosen}
        options={views.map((v) => ({ value: v.id, label: v.mine ? v.name : `${v.name} (shared by ${v.ownerName})` }))}
        onChange={(e) => choose(e.target.value)}
      />
      <Button variant="secondary" onClick={openSave}>
        Save view
      </Button>
      {view?.mine ? (
        <>
          <Button variant="secondary" disabled={busy} onClick={() => void update()}>
            Update view
          </Button>
          <Button variant="ghost" disabled={busy} onClick={() => setDeleting(true)}>
            Delete view
          </Button>
        </>
      ) : null}
      <Dialog
        open={saving}
        title="Save view"
        onClose={() => setSaving(false)}
        dismissDisabled={busy}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setSaving(false)} disabled={busy}>
              Cancel
            </Button>
            <Button onClick={() => void save()} disabled={busy}>
              Save
            </Button>
          </>
        }
      >
        <p>Saves the current filters, columns and sort.</p>
        <TextField label="View name" required maxLength={100} value={name} error={nameError} onChange={(e) => setName(e.target.value)} />
        <Checkbox label="Share with everyone in the company" checked={shared} onChange={(e) => setShared(e.target.checked)} />
      </Dialog>
      <ConfirmDialog
        open={deleting}
        title="Delete view"
        message={`Delete the view "${view?.name ?? ""}"? Others it is shared with lose it too.`}
        confirmLabel="Delete view"
        tone="danger"
        busy={busy}
        onConfirm={() => void remove()}
        onCancel={() => setDeleting(false)}
      />
    </div>
  );
}
