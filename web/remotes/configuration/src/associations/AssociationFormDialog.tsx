import { useCan, useCompany } from "@getaudits/host-contract";
import { Button, Checkbox, Dialog, FormErrors, SearchBox, SelectField, Spinner, TextField } from "@getaudits/ui-kit";
import { AddButton, AddLayer } from "@getaudits/ui-parts/add";
import { useEffect, useId, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import { DEFAULT_COMPANY_QUERY, listCompanies } from "../companies/companiesApi";
import AddLocation from "../add/AddLocation";
import { CustomFieldFormDialog } from "../custom-fields/CustomFieldFormDialog";
import { createCustomField, DEFAULT_CUSTOM_FIELD_QUERY, listCustomFields } from "../custom-fields/customFieldsApi";
import { DEFAULT_LOCATION_QUERY, listLocations } from "../locations/locationsApi";
import { ChecklistSelection, isEmptySelection, type ChecklistSelectionValue } from "../shared/ChecklistSelection";
import { APPLIES_TO, type AppliesTo, type AssociationIn, type AssociationOut } from "./associationsApi";

type Props = {
  association?: AssociationOut;
  onClose: () => void;
  onSave: (body: AssociationIn) => Promise<void>;
};

type Named = { id: string; name: string };
type Field = "name" | "companyId" | "locationIds" | "customFieldIds" | "checklists";
type Errors = Partial<Record<Field, string>>;

const toggle = (ids: string[], id: string, on: boolean) => (on ? [...new Set([...ids, id])] : ids.filter((x) => x !== id));
const needsLocations = (a: AppliesTo) => a !== "custom_fields";
const needsFields = (a: AppliesTo) => a !== "locations";

/** The server error codes each form field explains (routes/associations.py). */
const FIELD_OF: Record<string, Field> = {
  checklist_required: "checklists",
  invalid_department: "checklists",
  invalid_tag: "checklists",
  locations_required: "locationIds",
  invalid_location: "locationIds",
  custom_fields_required: "customFieldIds",
  invalid_custom_field: "customFieldIds",
  invalid_company: "companyId",
  duplicate_name: "name",
};

/**
 * Create or edit an association (FR-002-41, 42): its scope, checklists (individually, by
 * department or by tag), an optional company, locations and custom fields. A blank name takes the
 * custom fields' labels; a taken name gets a number added by the server.
 */
export function AssociationFormDialog({ association, onClose, onSave }: Props) {
  const client = usePlatformClient();
  const hostCompany = useCompany();
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const formId = `association-${ids}`;
  const [name, setName] = useState(association?.name ?? "");
  const [appliesTo, setAppliesTo] = useState<AppliesTo>((association?.appliesTo as AppliesTo | undefined) ?? "locations");
  const [companyId, setCompanyId] = useState(association ? (association.company?.id ?? "") : hostCompany.id);
  const [locationIds, setLocationIds] = useState<string[]>(association?.locations.map((l) => l.id) ?? []);
  const [fieldIds, setFieldIds] = useState<string[]>(association?.customFields.map((f) => f.id) ?? []);
  const [checklists, setChecklists] = useState<ChecklistSelectionValue>({
    checklistIds: association?.checklistIds ?? [],
    departmentIds: association?.checklistDepartmentIds ?? [],
    tagIds: association?.checklistTagIds ?? [],
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formErrors, setFormErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);
  const [companies, setCompanies] = useState<Named[] | null>(null);
  const [fields, setFields] = useState<{ id: string; label: string }[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const canAddField = useCan("custom_field:portal:create");
  const [addingField, setAddingField] = useState(false);

  useEffect(() => {
    const abort = new AbortController();
    Promise.all([
      listCompanies(client, { ...DEFAULT_COMPANY_QUERY, size: 100 }, abort.signal),
      listCustomFields(client, { ...DEFAULT_CUSTOM_FIELD_QUERY, size: 100 }, abort.signal),
    ]).then(
      ([companyPage, fieldPage]) => {
        setCompanies(companyPage.items.map((c) => ({ id: c.id, name: c.name })));
        setFields(fieldPage.items.map((f) => ({ id: f.id, label: f.label })));
      },
      (err: unknown) => {
        if (!isAbort(err)) setLoadError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client]);

  function check(): Errors {
    const found: Errors = {};
    if (isEmptySelection(checklists)) found.checklists = "Choose at least one checklist, department or tag";
    if (needsLocations(appliesTo) && locationIds.length === 0) found.locationIds = "Choose at least one location";
    if (needsFields(appliesTo) && fieldIds.length === 0) found.customFieldIds = "Choose at least one custom field";
    return found;
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const found = check();
    setErrors(found);
    setFormErrors([]);
    if (Object.keys(found).length) return;
    setSaving(true);
    try {
      await onSave({
        name: name.trim() || null,
        appliesTo,
        companyId: companyId || null,
        locationIds: needsLocations(appliesTo) ? locationIds : [],
        customFieldIds: needsFields(appliesTo) ? fieldIds : [],
        checklistIds: checklists.checklistIds,
        checklistDepartmentIds: checklists.departmentIds,
        checklistTagIds: checklists.tagIds,
      });
    } catch (err) {
      const problem = problemOf(err);
      const field = FIELD_OF[problem.code];
      if (field) setErrors({ [field]: problem.message });
      else setFormErrors([{ message: problem.message }]);
      setSaving(false);
    }
  }

  const kept = Object.fromEntries((association?.locations ?? []).map((l) => [l.id, l.name]));
  const keptFields = (association?.customFields ?? []).filter((f) => fields && !fields.some((x) => x.id === f.id));
  return (
    <Dialog
      open
      title={association ? `Edit ${association.name}` : "Add association"}
      onClose={onClose}
      dismissDisabled={saving}
      size="lg"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            {association ? "Save changes" : "Create association"}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={formErrors} />
        {loadError ? <p className="ga-field__error">{loadError}</p> : null}
        <TextField
          label="Name"
          maxLength={200}
          hint="Leave blank to name it after its custom fields. A name already in use gets a number."
          value={name}
          error={errors.name}
          onChange={(e) => setName(e.target.value)}
        />
        <SelectField
          label="Applies to"
          required
          value={appliesTo}
          options={APPLIES_TO}
          onChange={(e) => setAppliesTo(e.target.value as AppliesTo)}
        />
        <ChecklistSelection
          legend="Checklists"
          radioName={`checklists-${ids}`}
          value={checklists}
          onChange={setChecklists}
          allowAll={false}
          error={errors.checklists}
        />
        <SelectField
          label="Company"
          placeholder="All companies"
          value={companyId}
          error={errors.companyId}
          options={(companies ?? []).map((c) => ({ value: c.id, label: c.name }))}
          onChange={(e) => {
            setCompanyId(e.target.value);
            setLocationIds([]);
          }}
        />
        {needsLocations(appliesTo) ? (
          <LocationChoice
            companyId={companyId}
            value={locationIds}
            names={kept}
            error={errors.locationIds}
            onChange={setLocationIds}
          />
        ) : null}
        {needsFields(appliesTo) ? (
          <fieldset className="ga-fieldset">
            <legend>Custom fields</legend>
            {errors.customFieldIds ? <p className="ga-field__error" role="alert">{errors.customFieldIds}</p> : null}
            {fields === null && !loadError ? <Spinner label="Loading custom fields" /> : null}
            {(fields ?? []).map((f) => (
              <Checkbox
                key={f.id}
                label={f.label}
                checked={fieldIds.includes(f.id)}
                onChange={(e) => {
                  const on = e.target.checked;
                  setFieldIds((v) => toggle(v, f.id, on));
                }}
              />
            ))}
            {keptFields.map((f) => (
              <Checkbox
                key={f.id}
                label={`${f.label} (archived, kept until removed)`}
                checked={fieldIds.includes(f.id)}
                onChange={(e) => {
                  const on = e.target.checked;
                  setFieldIds((v) => toggle(v, f.id, on));
                }}
              />
            ))}
            {fields && fields.length === 0 && keptFields.length === 0 ? (
              <p className="ga-hint">{canAddField ? "No custom fields yet." : "No custom fields yet. Ask an administrator to add one."}</p>
            ) : null}
            {canAddField ? <AddButton label="Add custom field" onClick={() => setAddingField(true)} /> : null}
          </fieldset>
        ) : null}
      </form>
      {addingField ? (
        <CustomFieldFormDialog
          onClose={() => setAddingField(false)}
          onSave={async (body) => {
            const made = await createCustomField(client, body);
            setFields((list) => [...(list ?? []), { id: made.id, label: made.label }]);
            setFieldIds((chosen) => [...chosen, made.id]);
            setAddingField(false);
          }}
        />
      ) : null}
    </Dialog>
  );
}

type LocationProps = {
  companyId: string;
  value: string[];
  names: Record<string, string>;
  error?: string;
  onChange: (ids: string[]) => void;
};

/** Locations found by search, of the chosen company when there is one. */
function LocationChoice({ companyId, value, names, error, onChange }: LocationProps) {
  const client = usePlatformClient();
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<Named[] | null>(null);
  const [known, setKnown] = useState<Record<string, string>>(names);
  const [loadError, setLoadError] = useState<string | null>(null);
  const canAdd = useCan("location:portal:create");
  const [adding, setAdding] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    setLoadError(null);
    listLocations(client, { ...DEFAULT_LOCATION_QUERY, size: 25, search, companyId }, abort.signal).then(
      (page) => {
        const found = page.items.map((l) => ({ id: l.id, name: l.name }));
        setResults(found);
        setKnown((k) => ({ ...k, ...Object.fromEntries(found.map((l) => [l.id, l.name])) }));
      },
      (err: unknown) => {
        if (!isAbort(err)) setLoadError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client, search, companyId]);
  const offered = (results ?? []).filter((r) => !value.includes(r.id));
  return (
    <fieldset className="ga-fieldset">
      <legend>Locations</legend>
      <p className="ga-hint">Search finds active locations of the chosen company and the company chosen in the header.</p>
      {error ? <p className="ga-field__error" role="alert">{error}</p> : null}
      <SearchBox label="Search locations" onSearch={setSearch} />
      {value.map((id) => (
        <Checkbox key={id} label={known[id] ?? "Archived or unavailable location"} checked onChange={() => onChange(toggle(value, id, false))} />
      ))}
      {loadError ? <p className="ga-field__error">{loadError}</p> : null}
      {results === null && !loadError ? <Spinner label="Loading locations" /> : null}
      {offered.map((l) => (
        <Checkbox key={l.id} label={l.name} checked={false} onChange={() => onChange(toggle(value, l.id, true))} />
      ))}
      {canAdd ? <AddButton label="Add location" onClick={() => setAdding(true)} /> : null}
      {adding ? (
        <AddLayer>
          <AddLocation
            companyId={companyId || undefined}
            onClose={() => setAdding(false)}
            onAdded={(made) => {
              setKnown((k) => ({ ...k, [made.id]: made.name }));
              onChange(toggle(value, made.id, true));
              setAdding(false);
            }}
          />
        </AddLayer>
      ) : null}
    </fieldset>
  );
}
