import { can, useHost } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  Dialog,
  FormErrors,
  SelectField,
  Spinner,
  Stepper,
  TagField,
  TextArea,
  TextField,
  type FormError,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { listDepartments, DEFAULT_DEPARTMENT_QUERY, type DepartmentOut } from "../departments/departmentsApi";
import { ACTIONS } from "../features";
import { useTagOptions } from "../shared/useTagOptions";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import { TIER_LABEL, TIERS, type Tier } from "../users/usersApi";
import {
  activeCompanies,
  catalogue,
  LEVEL_LABEL,
  LEVELS,
  rank,
  type CatalogueRowOut,
  type CompanyOut,
  type Level,
  type PolicyIn,
  type PolicyOut,
} from "./accessApi";
import { HierarchyPicker, LocationPicker } from "./DataPickers";

const STEPS = ["Details", "Feature access", "Data access", "Review and save"];

type Violation = { feature?: string; action?: string };

export type PolicyBuilderProps = {
  /** The set to edit; omit to create one. */
  policy?: PolicyOut;
  onClose: () => void;
  onSave: (body: PolicyIn) => Promise<void>;
};

function initialLevels(policy?: PolicyOut): Record<string, Level> {
  const out: Record<string, Level> = {};
  for (const [feature, level] of Object.entries(policy?.levels ?? {})) {
    if (LEVELS.includes(level as Level)) out[feature] = level as Level;
  }
  return out;
}

/**
 * Four-step permission set builder (FR-002-20 to 25): details, feature access, data access, then
 * review. A level is offered only within the licence's ceiling and only when the caller holds
 * every action it grants; the server checks both again and its refusal is shown here.
 */
export function PolicyBuilder({ policy, onClose, onSave }: PolicyBuilderProps) {
  const client = usePlatformClient();
  const tagOptions = useTagOptions();
  const { entitlement } = useHost();
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const nameId = `policy-name-${ids}`;
  const [step, setStep] = useState(0);
  const [name, setName] = useState(policy?.name ?? "");
  const [description, setDescription] = useState(policy?.description ?? "");
  const [licence, setLicence] = useState<Tier>((policy?.licenceType as Tier | undefined) ?? "FULL");
  const [levels, setLevels] = useState<Record<string, Level>>(() => initialLevels(policy));
  const [specific, setSpecific] = useState(Boolean(policy?.companyIds.length));
  const [companyIds, setCompanyIds] = useState<string[]>(policy?.companyIds ?? []);
  const [locationTags, setLocationTags] = useState<string[]>(policy?.locationTags ?? []);
  const [departmentIds, setDepartmentIds] = useState<string[]>(policy?.departmentIds ?? []);
  const [locationIds, setLocationIds] = useState<string[]>(policy?.locationIds ?? []);
  const [nodeIds, setNodeIds] = useState<string[]>(policy?.hierarchyNodeIds ?? []);
  const [locationNames, setLocationNames] = useState<Record<string, string>>({});
  const [nodeNames, setNodeNames] = useState<Record<string, string>>({});
  const onLocationNames = useCallback((n: Record<string, string>) => setLocationNames(n), []);
  const onNodeNames = useCallback((n: Record<string, string>) => setNodeNames(n), []);
  const [departments, setDepartments] = useState<DepartmentOut[] | null>(null);
  const canSeeDepartments = can(entitlement, ACTIONS.department.view);
  const [rows, setRows] = useState<CatalogueRowOut[] | null>(null);
  const [companies, setCompanies] = useState<CompanyOut[] | null>(null);
  const [errors, setErrors] = useState<FormError[]>([]);
  const [refusal, setRefusal] = useState<{ message: string; violations: Violation[] } | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const fail = (err: unknown) => {
      if (!isAbort(err)) setErrors([{ message: problemOf(err).message }]);
    };
    catalogue(client, controller.signal).then((c) => setRows(c.rows), fail);
    activeCompanies(client, controller.signal).then(setCompanies, fail);
    if (canSeeDepartments) {
      listDepartments(client, { ...DEFAULT_DEPARTMENT_QUERY, size: 100 }, controller.signal).then(
        (page) => setDepartments(page.items),
        fail,
      );
    }
    return () => controller.abort();
  }, [client, canSeeDepartments]);

  /** Levels the caller may grant for a row: within the tier ceiling and their own access. */
  const allowed = useMemo(() => {
    const out: Record<string, { tier: Level[]; mine: Level[] }> = {};
    for (const row of rows ?? []) {
      const ceiling = rank(row.ceiling[licence] ?? "off");
      const tier = LEVELS.filter((l) => !row.comingSoon && rank(l) <= ceiling);
      const mine = tier.filter((l) => (row.actionsByLevel[l] ?? []).every((a) => can(entitlement, a)));
      out[row.feature] = { tier: tier.length ? tier : ["off"], mine: mine.length ? mine : ["off"] };
    }
    return out;
  }, [rows, licence, entitlement]);

  const levelOf = (feature: string): Level => {
    const level = levels[feature] ?? "off";
    return allowed[feature]?.tier.includes(level) ? level : "off";
  };
  /** Rows this set holds above the caller's own access (FR-002-28): kept, lowered, never raised. */
  const aboveMe = (rows ?? []).filter((r) => {
    const stored = initialLevels(policy)[r.feature] ?? "off";
    const mine = allowed[r.feature]?.mine ?? ["off"];
    return rank(stored) > rank(mine[mine.length - 1] ?? "off");
  });
  const limitedByMe = (rows ?? []).some((r) => (allowed[r.feature]?.mine.length ?? 1) < (allowed[r.feature]?.tier.length ?? 1));
  const granted = (rows ?? []).filter((r) => levelOf(r.feature) !== "off");
  const labelOf = (feature: string) => rows?.find((r) => r.feature === feature)?.label ?? feature;

  function next(): void {
    if (step === 0 && !name.trim()) {
      setErrors([{ message: "Enter a name.", field: nameId }]);
      return;
    }
    setErrors([]);
    setStep((s) => Math.min(s + 1, STEPS.length - 1));
  }

  async function save(): Promise<void> {
    setSaving(true);
    setRefusal(null);
    setErrors([]);
    try {
      await onSave({
        name: name.trim(),
        description: description.trim() || null,
        licenceType: licence,
        levels: Object.fromEntries((rows ?? []).map((r) => [r.feature, levelOf(r.feature)])),
        companyIds: specific ? companyIds : [],
        locationTags,
        locationIds,
        hierarchyNodeIds: nodeIds,
        departmentIds,
      });
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "above_your_access" || problem.code === "above_licence") {
        const violations = (problem.details as { violations?: Violation[] } | null)?.violations ?? [];
        setRefusal({ message: problem.message, violations });
      } else {
        setErrors([{ message: problem.message }]);
      }
    } finally {
      setSaving(false);
    }
  }

  const summary = (
    <aside aria-label="Summary" className="ga-summary">
      <p>
        <strong>{name.trim() || "Unnamed set"}</strong> ({TIER_LABEL[licence]})
      </p>
      {granted.length ? (
        <ul className="ga-summary__list">
          {granted.map((r) => (
            <li key={r.feature}>
              {r.label}: {LEVEL_LABEL[levelOf(r.feature)]!.toLowerCase()}
            </li>
          ))}
        </ul>
      ) : (
        <p>No feature access yet.</p>
      )}
    </aside>
  );

  return (
    <Dialog
      open
      title={policy ? `Edit ${policy.name}` : "New permission set"}
      onClose={onClose}
      dismissDisabled={saving}
      size="lg"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          {step > 0 ? (
            <Button onClick={() => setStep((s) => s - 1)} disabled={saving}>
              Back
            </Button>
          ) : null}
          {step < STEPS.length - 1 ? (
            <Button variant="primary" onClick={next}>
              Next
            </Button>
          ) : (
            <Button variant="primary" onClick={() => void save()} disabled={saving}>
              Save permission set
            </Button>
          )}
        </>
      }
    >
      <Stepper steps={STEPS} current={step} onSelect={setStep} label="Permission set steps" />
      <FormErrors errors={errors} />
      {aboveMe.length ? (
        <div className="ga-summary" role="note">
          This set grants more than you hold for {aboveMe.map((r) => r.label).join(", ")}. Those parts are read only
          above your own access: you can lower them, but not raise them.
        </div>
      ) : null}
      {refusal ? (
        <div className="ga-form-errors" role="alert">
          <p className="ga-form-errors__title">{refusal.message}</p>
          <ul>
            {refusal.violations.map((v, i) => (
              <li key={`${v.action ?? ""}-${i}`}>
                {labelOf(v.feature ?? "")}: {v.action}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {step === 0 ? (
        <>
          <TextField id={nameId} label="Name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
          <TextArea label="Description" maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
          <SelectField
            label="Licence"
            hint="The licence caps the highest level each feature can have."
            options={TIERS.map((t) => ({ value: t, label: TIER_LABEL[t]! }))}
            value={licence}
            onChange={(e) => setLicence(e.target.value as Tier)}
          />
        </>
      ) : null}

      {step === 1 ? (
        rows === null ? (
          <Spinner label="Loading features" />
        ) : (
          <>
            {limitedByMe ? <p className="ga-hint">Levels above your own access cannot be chosen.</p> : null}
            <table className="ga-table">
              <caption className="ga-visually-hidden">Feature access</caption>
              <thead>
                <tr>
                  <th scope="col">Feature</th>
                  <th scope="col">Access</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.feature}>
                    <th scope="row">
                      {r.label}
                      {r.comingSoon ? <span className="ga-tag"> Coming soon</span> : null}
                    </th>
                    <td>
                      <select
                        aria-label={`${r.label} level`}
                        className="ga-input ga-select"
                        disabled={r.comingSoon}
                        value={levelOf(r.feature)}
                        onChange={(e) => setLevels((l) => ({ ...l, [r.feature]: e.target.value as Level }))}
                      >
                        {LEVELS.map((l) => (
                          <option
                            key={l}
                            value={l}
                            disabled={!allowed[r.feature]?.mine.includes(l) && l !== levelOf(r.feature)}
                          >
                            {LEVEL_LABEL[l]}
                          </option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {summary}
          </>
        )
      ) : null}

      {step === 2 ? (
        <>
          <fieldset className="ga-fieldset">
            <legend>Companies</legend>
            <label className="ga-check">
              <input type="radio" name={`scope-${ids}`} checked={!specific} onChange={() => setSpecific(false)} /> All
              companies
            </label>
            <label className="ga-check">
              <input type="radio" name={`scope-${ids}`} checked={specific} onChange={() => setSpecific(true)} />{" "}
              Specific companies
            </label>
            {specific ? (
              companies === null ? (
                <Spinner label="Loading companies" />
              ) : (
                companies.map((c) => (
                  <Checkbox
                    key={c.id}
                    label={c.name}
                    checked={companyIds.includes(c.id)}
                    onChange={(e) =>
                      setCompanyIds((ids) => (e.target.checked ? [...ids, c.id] : ids.filter((id) => id !== c.id)))
                    }
                  />
                ))
              )
            ) : null}
          </fieldset>
          <LocationPicker
            radioName={`locations-${ids}`}
            value={locationIds}
            onChange={setLocationIds}
            onNames={onLocationNames}
          />
          <HierarchyPicker value={nodeIds} onChange={setNodeIds} onNames={onNodeNames} />
          <TagField
            label="Location tags"
            hint={tagOptions.hint ?? "Locations with any of these tags are included, now and when tagged later."}
            options={tagOptions.options}
            value={locationTags}
            onChange={setLocationTags}
          />
          {canSeeDepartments ? (
            <fieldset className="ga-fieldset">
              <legend>Departments</legend>
              <p className="ga-hint">None chosen means all departments. Archived departments cannot be newly chosen.</p>
              {departments === null ? (
                <Spinner label="Loading departments" />
              ) : (
                <>
                  {departments.map((d) => (
                    <Checkbox
                      key={d.id}
                      label={d.name}
                      checked={departmentIds.includes(d.id)}
                      onChange={(e) =>
                        setDepartmentIds((ids) => (e.target.checked ? [...ids, d.id] : ids.filter((id) => id !== d.id)))
                      }
                    />
                  ))}
                  {departmentIds
                    .filter((id) => !departments.some((d) => d.id === id))
                    .map((id) => (
                      <Checkbox
                        key={id}
                        label="Archived or unavailable department (kept until removed)"
                        checked
                        onChange={() => setDepartmentIds((ids) => ids.filter((x) => x !== id))}
                      />
                    ))}
                </>
              )}
            </fieldset>
          ) : null}
          {summary}
        </>
      ) : null}

      {step === 3 ? (
        <section aria-label="Review" className="ga-summary">
          <p>
            <strong>{name.trim()}</strong> ({TIER_LABEL[licence]})
          </p>
          <ul className="ga-summary__list">
            {granted.map((r) => (
              <li key={r.feature}>
                {r.label}: {LEVEL_LABEL[levelOf(r.feature)]}
              </li>
            ))}
            {granted.length === 0 ? <li>No feature access</li> : null}
          </ul>
          <p>
            Companies:{" "}
            {specific
              ? (companies ?? [])
                  .filter((c) => companyIds.includes(c.id))
                  .map((c) => c.name)
                  .join(", ") || "none chosen"
              : "all"}
          </p>
          {locationIds.length ? (
            <p>Locations: {locationIds.map((id) => locationNames[id] ?? "Unavailable location").join(", ")}</p>
          ) : null}
          {nodeIds.length ? (
            <p>Hierarchy nodes: {nodeIds.map((id) => nodeNames[id] ?? "Unavailable node").join(", ")}</p>
          ) : null}
          {locationTags.length ? <p>Location tags: {locationTags.join(", ")}</p> : null}
        </section>
      ) : null}
    </Dialog>
  );
}
