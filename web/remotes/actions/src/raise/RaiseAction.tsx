import { RaiseDialog, type RaiseDialogProps } from "./RaiseDialog";
import "../actions.css";

export type { AuditSource } from "./raiseModel";
export type { RaiseDialogProps as RaiseActionProps };

/**
 * Exposed `./RaiseAction` (006 plan, Actions remote): the Create action dialog, for the audits
 * module to raise an action from a question (FR-006-01, 19). It takes the host's client and
 * company like every screen of this module.
 */
export default function RaiseAction(props: RaiseDialogProps) {
  return <RaiseDialog {...props} />;
}
