import { useHost } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  EmptyState,
  ErrorPanel,
  FormErrors,
  PageHeader,
  SearchBox,
  SelectField,
  Spinner,
  TextField,
  type FormError,
} from "@getaudits/ui-kit";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useAuditsClient, usePlatformClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { startableApiAuditsChecklistsStartableGet, startAuditApiAuditsAuditsPost } from "../api/generated/audits/sdk.gen";
import type { AuditPicksOut } from "../api/generated/platform/types.gen";
import { auditPicksApiPlatformAuditPicksGet, auditSetupApiPlatformAuditSetupGet } from "../api/generated/platform/sdk.gen";
import { governanceOf, positionFor } from "../shared/governance";
import { useDepartments } from "../shared/useDepartments";
import {
  checklistsFor,
  choicesFromLink,
  groupByDepartment,
  locationsFor,
  setupDefault,
  setupErrors,
  startBody,
  todayIn,
  type Mode,
  type SetupField,
  type SetupValue,
  type StartableChecklist,
  type StartChoices,
} from "./startModel";

/** Choices survive a trip to an audit and "Back to setup" in the same tab (FR-005-07). */
const DRAFT_KEY = "getaudits-audits-start";

function savedDraft(): Partial<StartChoices> {
  try {
    return JSON.parse(sessionStorage.getItem(DRAFT_KEY) ?? "{}") as Partial<StartChoices>;
  } catch {
    return {};
  }
}

function SetupInput({
  field,
  value,
  error,
  onChange,
}: {
  field: SetupField;
  value: SetupValue | undefined;
  error?: string;
  onChange: (value: SetupValue) => void;
}) {
  const label = field.displayName || field.fieldName;
  if (field.fieldType === "single_choice") {
    return (
      <SelectField
        label={label}
        required={field.mandatory}
        placeholder="Choose"
        value={typeof value === "string" ? value : ""}
        options={field.options.map((o) => ({ value: o, label: o }))}
        error={error}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  if (field.fieldType === "multi_choice") {
    const chosen = Array.isArray(value) ? value : [];
    return (
      <fieldset className="ga-audits-setup__group">
        <legend>
          {label}
          {field.mandatory ? " (required)" : ""}
        </legend>
        {field.options.map((o) => (
          <Checkbox
            key={o}
            label={o}
            checked={chosen.includes(o)}
            onChange={(e) => onChange(e.target.checked ? [...chosen, o] : chosen.filter((c) => c !== o))}
          />
        ))}
        {error ? (
          <p className="ga-field__error" role="alert">
            {error}
          </p>
        ) : null}
      </fieldset>
    );
  }
  return (
    <TextField
      label={label}
      required={field.mandatory}
      type={field.fieldType === "number" ? "number" : field.fieldType === "email" ? "email" : "text"}
      value={typeof value === "string" ? value : ""}
      error={error}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

export type StartPageProps = { root: string };

/** Start a new audit: by location or by checklist, setup fields, then Start (FR-005-01 to 07). */
export function StartPage({ root }: StartPageProps) {
  const host = useHost();
  const audits = useAuditsClient();
  const platform = usePlatformClient();
  const departments = useDepartments();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [choices, setChoices] = useState<StartChoices>(() => {
    const link = choicesFromLink(params);
    const base: StartChoices = {
      mode: "location",
      companyId: host.company.id,
      locationId: "",
      checklistId: "",
      auditDate: "",
      dateChosen: false,
      auditorId: host.session.userId,
      setup: {},
      occurrenceId: "",
    };
    // A link from a schedule occurrence starts fresh; otherwise pick up where the user left off.
    return link.occurrenceId ? { ...base, ...link } : { ...base, ...savedDraft(), ...link };
  });
  const [picks, setPicks] = useState<AuditPicksOut | null>(null);
  const [checklists, setChecklists] = useState<StartableChecklist[] | null>(null);
  const [fields, setFields] = useState<SetupField[]>([]);
  const [loadError, setLoadError] = useState<ApiProblem | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<ApiProblem | null>(null);

  const set = (patch: Partial<StartChoices>) => setChoices((c) => ({ ...c, ...patch }));

  useEffect(() => {
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ ...choices, occurrenceId: "" }));
  }, [choices]);

  useEffect(() => {
    const abort = new AbortController();
    setLoadError(null);
    unwrap(startableApiAuditsChecklistsStartableGet({ client: audits, signal: abort.signal })).then(setChecklists, (err) => {
      if (!isAbort(err)) setLoadError(problemOf(err));
    });
    return () => abort.abort();
  }, [audits, reloadKey]);

  useEffect(() => {
    const abort = new AbortController();
    setPicks(null);
    unwrap(auditPicksApiPlatformAuditPicksGet({ client: platform, signal: abort.signal, query: { companyId: choices.companyId } })).then(
      setPicks,
      (err) => {
        if (!isAbort(err)) setLoadError(problemOf(err));
      },
    );
    return () => abort.abort();
  }, [platform, choices.companyId, reloadKey]);

  const location = picks?.locations.find((l) => l.id === choices.locationId);
  const checklist = checklists?.find((c) => c.id === choices.checklistId);
  const rules = picks?.rules ?? [];

  // Today at the chosen location, until the user picks a date themselves (FR-005-03).
  useEffect(() => {
    if (location && !choices.dateChosen) setChoices((c) => ({ ...c, auditDate: todayIn(location.timeZone) }));
  }, [location, choices.dateChosen]);

  useEffect(() => {
    if (!location || !checklist) {
      setFields([]);
      return;
    }
    const abort = new AbortController();
    unwrap(
      auditSetupApiPlatformAuditSetupGet({
        client: platform,
        signal: abort.signal,
        query: { checklistId: checklist.id, locationId: location.id, departmentIds: checklist.departmentIds, tagIds: checklist.tagIds },
      }),
    ).then(
      (out) => {
        setFields(out.fields);
        setChoices((c) => {
          const setup = { ...c.setup };
          for (const f of out.fields) if (!(f.id in setup)) setup[f.id] = setupDefault(f);
          return { ...c, setup };
        });
      },
      (err) => {
        if (!isAbort(err)) setLoadError(problemOf(err));
      },
    );
    return () => abort.abort();
  }, [platform, location, checklist]);

  const locationOptions = useMemo(
    () => (picks ? locationsFor(choices.mode === "checklist" ? checklist : undefined, picks.locations, rules) : []),
    [picks, choices.mode, checklist, rules],
  );
  const checklistOptions = useMemo(
    () => checklistsFor(checklists ?? [], choices.mode === "location" ? location : undefined, rules),
    [checklists, choices.mode, location, rules],
  );
  const groups = groupByDepartment(checklistOptions, departments.label, search);
  const errors = setupErrors(fields, choices.setup);
  const notAvailable =
    location && checklist && !checklistsFor([checklist], location, rules).length
      ? "This checklist is not available at this location."
      : null;
  const company = host.companies.find((c) => c.id === choices.companyId);
  const auditor = picks?.users.find((u) => u.id === choices.auditorId);

  const problems: FormError[] = [];
  if (!location) problems.push({ message: "Choose a location" });
  if (!checklist) problems.push({ message: "Choose a checklist" });
  if (notAvailable) problems.push({ message: notAvailable });
  if (!auditor) problems.push({ message: "Choose an auditor" });
  for (const message of Object.values(errors)) problems.push({ message });

  const start = async () => {
    setShown(true);
    if (problems.length || !location || !checklist || !auditor || !company) return;
    setStarting(true);
    setStartError(null);
    try {
      // 009 T15 (FR-009-19): the service decides whether the position is needed and good enough.
      const position = await positionFor(governanceOf(host.session).captureAtStart);
      const audit = await unwrap(
        startAuditApiAuditsAuditsPost({
          client: audits,
          body: { ...startBody(choices, { companyName: company.name, location, auditorName: auditor.name, fields }), ...(position ? { position } : {}) },
        }),
      );
      sessionStorage.removeItem(DRAFT_KEY);
      navigate(`${root}${audit.id}`);
    } catch (err) {
      setStartError(problemOf(err));
      setStarting(false);
    }
  };

  if (loadError) {
    return (
      <>
        <PageHeader title="Start a new audit" actions={<Link to={root}>Back to audits</Link>} />
        <ErrorPanel title="Could not load the start screen" message={loadError.message} code={loadError.code} onRetry={() => setReloadKey((k) => k + 1)} />
      </>
    );
  }
  if (!checklists || !picks) return <Spinner label="Loading" />;

  const locationField = (
    <SelectField
      label="Location"
      required
      placeholder={locationOptions.length ? "Choose a location" : "No locations available"}
      value={choices.locationId}
      options={locationOptions.map((l) => ({ value: l.id, label: l.code ? `${l.name} (${l.code})` : l.name }))}
      onChange={(e) => set({ locationId: e.target.value })}
    />
  );

  const checklistField = (
    <fieldset className="ga-audits-start__checklists">
      <legend>Checklist (required)</legend>
      <SearchBox label="Search checklists" onSearch={setSearch} />
      {groups.length === 0 ? (
        <EmptyState
          title="No checklists"
          description={location && choices.mode === "location" ? "No published checklist is available at this location." : "No published checklist is available to you."}
        />
      ) : (
        groups.map((g) => (
          <div key={g.key || "none"} role="group" aria-label={g.name} className="ga-audits-start__group">
            <h2 className="ga-audits-start__group-name">{g.name}</h2>
            {g.checklists.map((c) => (
              <label key={`${g.key}-${c.id}`} className="ga-audits-start__option">
                <input
                  type="radio"
                  name={`checklist-${g.key || "none"}`}
                  checked={choices.checklistId === c.id}
                  onChange={() => set({ checklistId: c.id })}
                />
                {c.name} <span className="ga-audits-start__version">v{c.versionNumber}</span>
              </label>
            ))}
          </div>
        ))
      )}
    </fieldset>
  );

  const modes: { key: Mode; label: string }[] = [
    { key: "location", label: "Start with location" },
    { key: "checklist", label: "Start with checklist" },
  ];

  return (
    <>
      <PageHeader title="Start a new audit" actions={<Link to={root}>Back to audits</Link>} />
      <div role="group" aria-label="Start mode" className="ga-audits-tabs">
        {modes.map((m) => (
          <button key={m.key} type="button" className="ga-audits-tabs__tab" aria-pressed={choices.mode === m.key} onClick={() => set({ mode: m.key })}>
            {m.label}
          </button>
        ))}
      </div>
      {choices.occurrenceId ? <p className="ga-audits-start__note">Starting from a scheduled audit. The audit will be linked to it.</p> : null}
      <form
        className="ga-audits-start"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void start();
        }}
      >
        {shown && problems.length ? <FormErrors errors={problems} /> : null}
        {startError ? <FormErrors title="Could not start the audit" errors={[{ message: startError.message }]} /> : null}
        <SelectField
          label="Company"
          required
          value={choices.companyId}
          options={host.companies.map((c) => ({ value: c.id, label: c.name }))}
          onChange={(e) => set({ companyId: e.target.value, locationId: "", auditorId: host.session.userId })}
        />
        {choices.mode === "location" ? locationField : checklistField}
        {choices.mode === "location" ? checklistField : locationField}
        <TextField
          label="Date"
          type="date"
          required
          value={choices.auditDate}
          hint={location ? `Today at ${location.name} is ${todayIn(location.timeZone)}.` : undefined}
          onChange={(e) => set({ auditDate: e.target.value, dateChosen: true })}
        />
        <SelectField
          label="Auditor"
          required
          value={choices.auditorId}
          disabled={picks.users.length <= 1}
          options={picks.users.map((u) => ({ value: u.id, label: u.name }))}
          onChange={(e) => set({ auditorId: e.target.value })}
        />
        {fields.length ? (
          <fieldset className="ga-audits-setup">
            <legend>Setup</legend>
            {fields.map((f) => (
              <SetupInput
                key={f.id}
                field={f}
                value={choices.setup[f.id]}
                error={shown ? errors[f.id] : undefined}
                onChange={(value) => set({ setup: { ...choices.setup, [f.id]: value } })}
              />
            ))}
          </fieldset>
        ) : null}
        <div className="ga-audits-start__actions">
          <Button type="submit" disabled={starting}>
            {starting ? "Starting" : "Start"}
          </Button>
        </div>
      </form>
    </>
  );
}
