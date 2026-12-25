import { SelectField, TextArea } from "@getaudits/ui-kit";
import type { Recipients } from "../api/generated/notifications/types.gen";
import { PickList } from "@getaudits/ui-parts/pick-list";
import { asOptions, type Picks } from "./picks";

export type RecipientDraft = { users: string[]; roles: string[]; hierarchyLevel: string; emails: string };

export const MAX_PEOPLE = 200;
const ADDRESS = /^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$/;

export function recipientDraft(r?: Recipients | null): RecipientDraft {
  return {
    users: [...(r?.users ?? [])],
    roles: [...(r?.roles ?? [])],
    hierarchyLevel: r?.hierarchyLevel ?? "",
    emails: (r?.emails ?? []).join("\n"),
  };
}

export function emailList(text: string): string[] {
  return [...new Set(text.split(/[\s,;]+/).map((e) => e.trim().toLowerCase()).filter(Boolean))];
}

/** The service's rules for a recipient list (`Recipients`), checked before sending. */
export function recipientProblem(d: RecipientDraft, allowEmails: boolean): string | undefined {
  const emails = allowEmails ? emailList(d.emails) : [];
  const bad = emails.find((e) => !ADDRESS.test(e));
  if (bad) return `${bad} is not an email address.`;
  if (!d.users.length && !d.roles.length && !d.hierarchyLevel && !emails.length) return "Choose at least one recipient.";
  if (d.users.length > MAX_PEOPLE || d.roles.length > MAX_PEOPLE || emails.length > MAX_PEOPLE) return `Use at most ${MAX_PEOPLE} of each kind of recipient.`;
  return undefined;
}

export function toRecipients(d: RecipientDraft, allowEmails: boolean): Recipients {
  return {
    users: d.users,
    roles: d.roles,
    hierarchyLevel: d.hierarchyLevel || null,
    emails: allowEmails ? emailList(d.emails) : [],
  };
}

export type RecipientsFieldProps = {
  legend: string;
  idPrefix: string;
  value: RecipientDraft;
  onChange: (next: RecipientDraft) => void;
  picks: Picks;
  /** Plain addresses are allowed for distribution rules only. */
  allowEmails: boolean;
  error?: string;
};

/** People, roles, a level of the location's hierarchy and, where allowed, email addresses. */
export function RecipientsField({ legend, idPrefix, value, onChange, picks, allowEmails, error }: RecipientsFieldProps) {
  return (
    <fieldset className="ga-picklist">
      <legend>{legend}</legend>
      <PickList
        legend="People"
        options={picks.users.map((u) => ({ id: u.id, label: u.name, hint: u.email ?? undefined }))}
        value={value.users}
        onChange={(users) => onChange({ ...value, users })}
        emptyText="No active people."
      />
      <PickList legend="Roles" options={asOptions(picks.roles)} value={value.roles} onChange={(roles) => onChange({ ...value, roles })} emptyText="No active roles." />
      <SelectField
        id={`${idPrefix}-level`}
        label="People at a level of the location's hierarchy"
        hint="For example everyone at the area level above the audited location."
        placeholder="No level"
        options={picks.levels.map((l) => ({ value: l.id, label: l.name }))}
        value={value.hierarchyLevel}
        onChange={(e) => onChange({ ...value, hierarchyLevel: e.target.value })}
      />
      {allowEmails ? (
        <TextArea
          id={`${idPrefix}-emails`}
          label="Email addresses"
          hint="People outside GetAudits. One per line, or separated by commas."
          rows={3}
          value={value.emails}
          onChange={(e) => onChange({ ...value, emails: e.target.value })}
        />
      ) : null}
      {error ? (
        <p className="ga-field__error" role="alert">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

/** A short description of a stored recipient list, for tables. */
export function describeRecipients(r: Recipients, picks: Picks | null): string {
  const parts: string[] = [];
  if (r.users?.length) parts.push(`${r.users.length} ${r.users.length === 1 ? "person" : "people"}`);
  if (r.roles?.length) parts.push(`${r.roles.length} ${r.roles.length === 1 ? "role" : "roles"}`);
  if (r.hierarchyLevel) parts.push(`level ${picks?.levels.find((l) => l.id === r.hierarchyLevel)?.name ?? "no longer available"}`);
  if (r.emails?.length) parts.push(`${r.emails.length} ${r.emails.length === 1 ? "address" : "addresses"}`);
  return parts.join(", ") || "None";
}
