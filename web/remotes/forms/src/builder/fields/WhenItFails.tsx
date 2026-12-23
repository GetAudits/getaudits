import { Checkbox } from "@getaudits/ui-kit";
import type { ChoiceQuestion } from "../model";
import { IdPicker, type Named } from "./IdPicker";

export type Picks = { users: Named[]; roles: Named[]; loading: boolean; error?: string };

export const MAX_NOTIFY_USERS = 10;
export const MAX_NOTIFY_ROLES = 5;
export const NEEDS_FAILED = "Mark an answer as failed to use these.";

/**
 * What happens when the question is answered with a failed answer (019 FR-019-05, 06): raise an
 * action even where actions are raised by hand, and email chosen people and roles. Both need an
 * answer marked failed (BR-019-02).
 */
export function WhenItFails({
  q,
  picks,
  onChange,
}: {
  q: ChoiceQuestion;
  picks: Picks;
  onChange: (fn: (q: ChoiceQuestion) => void) => void;
}) {
  const canFail = (q.options ?? []).some((o) => o.failed);
  const notify = q.notifyOnFail ?? { userIds: [], roleIds: [] };
  return (
    <fieldset className="ga-builder__list-editor">
      <legend>When it fails</legend>
      {!canFail && <p className="ga-forms-card__meta">{NEEDS_FAILED}</p>}
      <Checkbox
        label="Raise an action"
        hint="Even where actions are raised by hand. The actions settings still choose who and when."
        disabled={!canFail}
        checked={canFail && (q.actionRequired ?? false)}
        onChange={(e) => {
          const value = e.target.checked;
          onChange((x) => {
            x.actionRequired = value;
          });
        }}
      />
      {picks.error ? (
        <p className="ga-field__error" role="alert">
          {`People and roles cannot be loaded: ${picks.error}`}
        </p>
      ) : (
        <>
          <IdPicker
            label="Email these people"
            hint={`Up to ${MAX_NOTIFY_USERS}. Type a name.`}
            items={picks.users}
            max={MAX_NOTIFY_USERS}
            disabled={!canFail || picks.loading}
            value={canFail ? (notify.userIds ?? []) : []}
            onChange={(ids) =>
              onChange((x) => {
                x.notifyOnFail = { userIds: ids, roleIds: x.notifyOnFail?.roleIds ?? [] };
              })
            }
          />
          <IdPicker
            label="Email people with these roles"
            hint={`Up to ${MAX_NOTIFY_ROLES}.`}
            items={picks.roles}
            max={MAX_NOTIFY_ROLES}
            disabled={!canFail || picks.loading}
            value={canFail ? (notify.roleIds ?? []) : []}
            onChange={(ids) =>
              onChange((x) => {
                x.notifyOnFail = { userIds: x.notifyOnFail?.userIds ?? [], roleIds: ids };
              })
            }
          />
        </>
      )}
    </fieldset>
  );
}
