import { Button, Checkbox, Dialog, FormErrors, Spinner, TagField, TextField } from "@getaudits/ui-kit";
import { useEffect, useId, useMemo, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { PERMISSIONS, scopeChoices, type ApiKeyIn, type Permission, type ScopeChoice } from "./apiKeysApi";

type Props = {
  onClose: () => void;
  onSave: (body: ApiKeyIn) => Promise<void>;
};

const DAY = 24 * 60 * 60 * 1000;
const isoDate = (d: Date) => d.toISOString().slice(0, 10);

/** Labels that name one choice each (a repeated label gets the start of its id). */
function byLabel(choices: ScopeChoice[]): Map<string, string> {
  const counts = new Map<string, number>();
  for (const c of choices) counts.set(c.label, (counts.get(c.label) ?? 0) + 1);
  return new Map(choices.map((c) => [counts.get(c.label)! > 1 ? `${c.label} ${c.id.slice(0, 6)}` : c.label, c.id]));
}

/**
 * Create a key: name, permissions, optional company and location limits, optional expiry up to
 * 2 years (FR-011-01, 02). The secret is shown by the page after the key is made.
 */
export function ApiKeyFormDialog({ onClose, onSave }: Props) {
  const client = usePlatformClient();
  const formId = `api-key-form-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [name, setName] = useState("");
  const [permissions, setPermissions] = useState<Permission[]>([]);
  const [companies, setCompanies] = useState<string[]>([]);
  const [locations, setLocations] = useState<string[]>([]);
  const [expires, setExpires] = useState("");
  const [choices, setChoices] = useState<{ companies: Map<string, string>; locations: Map<string, string> } | null>(
    null,
  );
  const [fieldErrors, setFieldErrors] = useState<{ name?: string; permissions?: string; expires?: string }>({});
  const [errors, setErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);
  // A failed load keeps the limits unknown: Create stays off, so a key meant to be limited is
  // never made for every company and location (CodeAnt on #403).
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const today = useMemo(() => new Date(), []);
  const minDate = isoDate(new Date(today.getTime() + DAY));
  const maxDate = isoDate(new Date(today.getTime() + 729 * DAY));

  useEffect(() => {
    const abort = new AbortController();
    setLoadError(null);
    scopeChoices(client, abort.signal)
      .then((found) => setChoices({ companies: byLabel(found.companies), locations: byLabel(found.locations) }))
      .catch((err: unknown) => {
        if (abort.signal.aborted) return;
        setLoadError(`Companies and locations could not be loaded: ${problemOf(err).message}`);
      });
    return () => abort.abort();
  }, [client, attempt]);

  function toggle(value: Permission, on: boolean) {
    setPermissions((current) => (on ? [...current, value] : current.filter((p) => p !== value)));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const problems: typeof fieldErrors = {};
    if (!name.trim()) problems.name = "Enter a name";
    if (permissions.length === 0) problems.permissions = "Choose at least one permission";
    if (expires && (expires < minDate || expires > maxDate)) {
      problems.expires = "Choose a date from tomorrow to 2 years from today";
    }
    setFieldErrors(problems);
    if (Object.keys(problems).length > 0 || choices === null) return;
    setErrors([]);
    setSaving(true);
    try {
      await onSave({
        name: name.trim(),
        permissions: PERMISSIONS.map((p) => p.value).filter((p) => permissions.includes(p)),
        companyIds: companies.map((label) => choices.companies.get(label)!).filter(Boolean),
        locationIds: locations.map((label) => choices.locations.get(label)!).filter(Boolean),
        // The end of the chosen day, UTC.
        expiresAt: expires ? `${expires}T23:59:59Z` : null,
      });
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "name_taken" || problem.fieldErrors.name) {
        setFieldErrors({ name: problem.fieldErrors.name ?? problem.message });
      } else if (problem.code === "invalid_expiry") {
        setFieldErrors({ expires: problem.message });
      } else {
        setErrors([{ message: problem.message }]);
      }
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title="Add API key"
      onClose={onClose}
      dismissDisabled={saving}
      size="md"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving || choices === null}>
            Create key
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={errors} />
        <TextField
          label="Name"
          hint="Say what uses the key, for example Payroll sync."
          required
          maxLength={100}
          value={name}
          error={fieldErrors.name}
          onChange={(e) => setName(e.target.value)}
        />
        <fieldset
          className="ga-fieldset"
          aria-describedby={fieldErrors.permissions ? `${formId}-permissions-error` : undefined}
        >
          <legend>Permissions</legend>
          {PERMISSIONS.map((p) => (
            <Checkbox
              key={p.value}
              label={p.label}
              hint={p.hint}
              checked={permissions.includes(p.value)}
              onChange={(e) => toggle(p.value, e.target.checked)}
            />
          ))}
          {fieldErrors.permissions ? (
            <p id={`${formId}-permissions-error`} className="ga-field__error" role="alert">
              {fieldErrors.permissions}
            </p>
          ) : null}
        </fieldset>
        {choices === null && loadError ? (
          <div className="ga-form-errors" role="alert">
            <p className="ga-form-errors__title">{loadError}</p>
            <Button onClick={() => setAttempt((n) => n + 1)}>Try again</Button>
          </div>
        ) : choices === null ? (
          <Spinner label="Loading companies and locations" />
        ) : (
          <>
            <TagField
              label="Limit to companies"
              hint="Leave empty for every company."
              options={[...choices.companies.keys()]}
              value={companies}
              onChange={setCompanies}
              maxTags={200}
            />
            <TagField
              label="Limit to locations"
              hint="Leave empty for every location the companies have."
              options={[...choices.locations.keys()]}
              value={locations}
              onChange={setLocations}
              maxTags={500}
            />
          </>
        )}
        <TextField
          label="Expires on"
          hint="Optional. The key stops working at the end of this day (UTC), at most 2 years from today."
          type="date"
          min={minDate}
          max={maxDate}
          value={expires}
          error={fieldErrors.expires}
          onChange={(e) => setExpires(e.target.value)}
        />
      </form>
    </Dialog>
  );
}
