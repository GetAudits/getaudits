import { Button, Dialog, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense } from "react";
import type { RaiseDialogProps } from "./RaiseDialog";
import "../actions.css";

export type { AuditSource } from "./raiseModel";
export type { RaiseDialogProps as RaiseActionProps };

/** Shown when the dialog's own files cannot be loaded, so the audit around it carries on. */
function CouldNotLoad({ open, onClose }: RaiseDialogProps) {
  return (
    <Dialog open={open} title="Create action" onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
      <p role="alert">Could not open the form. Check your connection, reload the page and try again.</p>
    </Dialog>
  );
}

const RaiseDialog = lazy(() =>
  import("./RaiseDialog").then(
    (m) => ({ default: m.RaiseDialog }),
    () => ({ default: CouldNotLoad }),
  ),
);

/**
 * Exposed `./RaiseAction` (006 plan, Actions remote): the Create action dialog, for the audits
 * module to raise an action from a question (FR-006-01, 19). It takes the host's client and
 * company like every screen of this module, and is its own chunk (024: the size budget).
 */
export default function RaiseAction(props: RaiseDialogProps) {
  return (
    <Suspense fallback={<Spinner label="Loading" />}>
      <RaiseDialog {...props} />
    </Suspense>
  );
}
