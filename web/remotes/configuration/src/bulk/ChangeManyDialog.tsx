import { Button, Dialog, FormErrors } from "@getaudits/ui-kit";
import { useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import {
  applyChange,
  checkLocations,
  checkUsers,
  counted,
  undoChange,
  type BulkChangeOut,
  type LocationChange,
  type LocationMatch,
  type Target,
  type UserChange,
  type UserMatch,
} from "./bulkApi";
import { ChangeItems } from "./ChangeItems";
import { LocationFields, UserFields } from "./fields";
import "./bulk.css";

type Props = {
  /** How many records were chosen. */
  count: number;
  onClose: () => void;
  /** Records were saved or put back: the list behind should load again. */
  onSaved: () => void;
} & ({ kind: "location"; target: Target<LocationMatch> } | { kind: "user"; target: Target<UserMatch> });

type Change = LocationChange & UserChange;

/** Only what the person set: an empty list or a field left alone is not part of the change. */
function wanted(change: Change): Change {
  return Object.fromEntries(
    Object.entries(change).filter(([, v]) => v !== undefined && !(Array.isArray(v) && v.length === 0)),
  ) as Change;
}

/**
 * Change many at once (FR-032-02 to 07): say what changes, see every record before and after,
 * then save. Nothing is saved until the last button.
 */
export function ChangeManyDialog(props: Props) {
  const { kind, count, onClose, onSaved } = props;
  const client = usePlatformClient();
  const [change, setChange] = useState<Change>({});
  const [checked, setChecked] = useState<BulkChangeOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const body = wanted(change);
  const set = (part: Partial<Change>) => setChange((c) => ({ ...c, ...part }));

  async function run(work: () => Promise<BulkChangeOut>, saved = false): Promise<void> {
    setBusy(true);
    setError(null);
    try {
      setChecked(await work());
      if (saved) onSaved();
    } catch (err) {
      setError(problemOf(err).message);
    } finally {
      setBusy(false);
    }
  }

  const check = () => {
    if (Object.keys(body).length === 0) {
      setError("Choose at least one thing to change.");
      return;
    }
    void run(() => (props.kind === "location" ? checkLocations(client, props.target, body) : checkUsers(client, props.target, body)));
  };

  const ready = checked?.counts.ready ?? 0;
  const done = checked?.undoneAt
    ? `${counted(kind, checked.counts.undone ?? 0)} put back.`
    : checked?.appliedAt
      ? `${counted(kind, checked.counts.changed ?? 0)} changed. You can undo this for 24 hours.`
      : null;
  const step = !checked ? "Step 1 of 2: what should change?" : done ? null : "Step 2 of 2: check. Nothing is saved yet.";

  return (
    <Dialog
      open
      size="lg"
      title={`Change ${counted(kind, count)}`}
      description={step ?? undefined}
      onClose={onClose}
      dismissDisabled={busy}
      footer={
        !checked ? (
          <>
            <Button onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            <Button variant="primary" loading={busy} onClick={check}>
              Check the change
            </Button>
          </>
        ) : done ? (
          <>
            {checked.canUndo ? (
              <Button loading={busy} onClick={() => void run(() => undoChange(client, checked.id), true)}>
                Undo
              </Button>
            ) : null}
            <Button variant="primary" onClick={onClose} disabled={busy}>
              Done
            </Button>
          </>
        ) : (
          <>
            <Button onClick={() => setChecked(null)} disabled={busy}>
              Back
            </Button>
            <Button
              variant="primary"
              loading={busy}
              disabled={ready === 0}
              onClick={() => void run(() => applyChange(client, checked.id), true)}
            >
              {ready === 0 ? "Nothing to change" : `Change ${counted(kind, ready)}`}
            </Button>
          </>
        )
      }
    >
      {error ? <FormErrors errors={[{ message: error }]} /> : null}
      {done ? (
        <p role="status" className="ga-change-done">
          {done}
        </p>
      ) : null}
      {/* Kept while the check shows, so Back returns to what was filled in. */}
      <div hidden={checked !== null}>
        {kind === "location" ? <LocationFields change={change} set={set} /> : <UserFields change={change} set={set} />}
      </div>
      {checked ? <ChangeItems change={checked} /> : null}
    </Dialog>
  );
}
