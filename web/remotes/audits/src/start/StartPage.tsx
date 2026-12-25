import { useCan, useHost } from "@getaudits/host-contract";
import {
  Button,
  EmptyState,
  ErrorPanel,
  FormErrors,
  PageHeader,
  SearchBox,
  SelectField,
  Spinner,
  Switch,
  TextField,
  type FormError,
} from "@getaudits/ui-kit";
import { useAddInPlace } from "@getaudits/ui-parts/add";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useAuditsClient, usePlatformClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import {
  peopleAtLocationApiAuditsPeopleSeenAtLocationLocationIdGet,
  startableApiAuditsChecklistsStartableGet,
  startAuditApiAuditsAuditsPost,
} from "../api/generated/audits/sdk.gen";
import type { PersonSeenOut } from "../api/generated/audits/types.gen";
import type { AuditPicksOut } from "../api/generated/platform/types.gen";
import { auditPicksApiPlatformAuditPicksGet, auditSetupApiPlatformAuditSetupGet } from "../api/generated/platform/sdk.gen";
import { governanceOf, positionFor } from "../shared/governance";
import { SetupInput } from "./SetupInput";
import { useDepartments } from "../shared/useDepartments";
import {
  checklistsFor,
  choicesFromLink,
  groupByDepartment,
  locationsFor,
  personSeenProblem,
  setupDefault,
  setupErrors,
  startBody,
  todayIn,
  type Mode,
  type SetupField,
  type StartableChecklist,
  type StartChoices,
} from "./startModel";

/** How often, and for how long, the page looks for a checklist it has just added (024 plan A2). */
const LOOK_EVERY_MS = 3_000;
const LOOK_FOR_MS = 120_000;

/** Choices survive a trip to an audit and "Back to setup" in the same tab (FR-005-07). */
const DRAFT_KEY = "getaudits-audits-start";

function savedDraft(): Partial<StartChoices> {
  try {
    return JSON.parse(sessionStorage.getItem(DRAFT_KEY) ?? "{}") as Partial<StartChoices>;
  } catch {
    return {};
  }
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
      personSeenId: "",
    };
    // A link from a schedule occurrence starts fresh; otherwise pick up where the user left off.
    return link.occurrenceId ? { ...base, ...link } : { ...base, ...savedDraft(), ...link };
  });
  const [picks, setPicks] = useState<AuditPicksOut | null>(null);
  const [checklists, setChecklists] = useState<StartableChecklist[] | null>(null);
  const [fields, setFields] = useState<SetupField[]>([]);
  const [people, setPeople] = useState<PersonSeenOut[] | null>(null);
  const [loadError, setLoadError] = useState<ApiProblem | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<ApiProblem | null>(null);

  // A checklist added here reaches audits a little later; until then the page keeps looking.
  const [awaited, setAwaited] = useState<{ id: string; name: string; late?: boolean } | null>(null);
  const [peopleKey, setPeopleKey] = useState(0);
  const picksFor = useRef("");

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
    // Read again after an addition, the lists stay on show, and so does what is typed.
    if (picksFor.current !== choices.companyId) setPicks(null);
    picksFor.current = choices.companyId;
    unwrap(auditPicksApiPlatformAuditPicksGet({ client: platform, signal: abort.signal, query: { companyId: choices.companyId } })).then(
      setPicks,
      (err) => {
        if (!isAbort(err)) setLoadError(problemOf(err));
      },
    );
    return () => abort.abort();
  }, [platform, choices.companyId, reloadKey]);

  useEffect(() => {
    if (!awaited || awaited.late) return;
    const abort = new AbortController();
    const until = Date.now() + LOOK_FOR_MS;
    let timer = 0;
    const look = async () => {
      const list = await unwrap(startableApiAuditsChecklistsStartableGet({ client: audits, signal: abort.signal })).catch(() => null);
      if (abort.signal.aborted) return;
      if (list?.some((c) => c.id === awaited.id)) {
        setChecklists(list);
        setChoices((c) => ({ ...c, checklistId: awaited.id }));
        setAwaited(null);
      } else if (Date.now() >= until) setAwaited({ ...awaited, late: true });
      else timer = window.setTimeout(() => void look(), LOOK_EVERY_MS);
    };
    void look();
    return () => {
      abort.abort();
      window.clearTimeout(timer);
    };
  }, [audits, awaited]);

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

  // 009 FR-009-26: people seen at the location, when the checklist asks for one.
  const asksPerson = checklist?.personSeen === "optional" || checklist?.personSeen === "required";
  useEffect(() => {
    if (!location || !asksPerson) {
      setPeople(null);
      return;
    }
    const abort = new AbortController();
    unwrap(
      peopleAtLocationApiAuditsPeopleSeenAtLocationLocationIdGet({ client: audits, signal: abort.signal, path: { location_id: location.id } }),
    ).then(setPeople, (err) => {
      if (!isAbort(err)) setLoadError(problemOf(err));
    });
    return () => abort.abort();
  }, [audits, location, asksPerson, peopleKey]);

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
  const personProblem = asksPerson && people ? personSeenProblem(checklist?.personSeen, choices.personSeenId, people) : null;
  if (personProblem) problems.push({ message: personProblem });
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
          body: {
            ...startBody(asksPerson ? choices : { ...choices, personSeenId: "" }, { companyName: company.name, location, auditorName: auditor.name, fields }),
            ...(position ? { position } : {}),
          },
        }),
      );
      sessionStorage.removeItem(DRAFT_KEY);
      navigate(`${root}${audit.id}`);
    } catch (err) {
      setStartError(problemOf(err));
      setStarting(false);
    }
  };

  const addLocation = useAddInPlace(host, {
    allowed: useCan("location:portal:create"),
    remote: "configuration",
    exposed: "AddLocation",
    label: "Add location",
    props: { companyId: choices.companyId },
    onAdded: (item) => {
      set({ locationId: item.id, personSeenId: "" });
      setReloadKey((k) => k + 1);
    },
  });
  const mayMake = useCan("checklist:portal:create");
  const mayPublish = useCan("checklist:portal:edit");
  const addChecklist = useAddInPlace(host, {
    allowed: mayMake && mayPublish,
    remote: "forms",
    exposed: "AddChecklist",
    label: "Add checklist",
    onAdded: setAwaited,
  });
  const addPerson = useAddInPlace(host, {
    allowed: useCan("person_seen:portal:create"),
    remote: "configuration",
    exposed: "AddPersonSeen",
    label: "Add person seen",
    props: { locationId: choices.locationId },
    onAdded: (item) => {
      set({ personSeenId: item.id });
      setPeopleKey((k) => k + 1);
    },
  });

  if (loadError) {
    return (
      <>
        <PageHeader title="Start a new audit" description="Choose where you are and which checklist you are using." />
        <ErrorPanel title="Could not load the start screen" message={loadError.message} code={loadError.code} onRetry={() => setReloadKey((k) => k + 1)} />
      </>
    );
  }
  if (!checklists || !picks) return <Spinner label="Loading" />;

  const locationField = (
    <div>
    <SelectField
      label="Location"
      required
      placeholder={locationOptions.length ? "Choose a location" : "No locations available"}
      value={choices.locationId}
      options={locationOptions.map((l) => ({ value: l.id, label: l.code ? `${l.name} (${l.code})` : l.name }))}
      hint={!picks.locations.length && !addLocation.button ? "Ask an administrator to add a location." : undefined}
      onChange={(e) => set({ locationId: e.target.value, personSeenId: "" })}
    />
    {addLocation.button}
    </div>
  );

  const checklistField = (
    <fieldset className="ga-audits-start__checklists">
      <legend>Checklist (required)</legend>
      <SearchBox label="Search checklists" onSearch={setSearch} />
      {awaited ? (
        <p role="status" className="ga-audits-start__note">
          {awaited.late
            ? `"${awaited.name}" is taking longer than usual. Reload the page in a minute to use it.`
            : `Getting "${awaited.name}" ready. It is chosen for you when it arrives, usually within a minute.`}
        </p>
      ) : null}
      {groups.length === 0 && checklistOptions.length ? (
        <EmptyState title="No checklists match" description="Change or clear the search." />
      ) : groups.length === 0 ? (
        awaited ? null : <EmptyState
          title="No checklists"
          description={`${location && choices.mode === "location" ? "No published checklist is available at this location." : "No published checklist is available to you."}${addChecklist.button ? "" : " Ask an administrator to add one."}`}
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
      {addChecklist.button}
    </fieldset>
  );

  const modes: { value: Mode; label: string }[] = [
    { value: "location", label: "Start with location" },
    { value: "checklist", label: "Start with checklist" },
  ];

  return (
    <>
      <PageHeader
        title="Start a new audit"
        description="Choose where you are and which checklist you are using."
        actions={
          <>
            <Link className="ga-button ga-button--secondary" to={`${root}start-group`}>Start a group audit</Link>
          </>
        }
      />
      <Switch label="Start mode" options={modes} value={choices.mode} onChange={(mode) => set({ mode })} />
      {choices.occurrenceId ? <p className="ga-audits-start__note">Starting from a scheduled audit. The audit will be linked to it.</p> : null}
      <form
        className="ga-audits-start ga-audits-start--split"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void start();
        }}
      >
        {shown && problems.length ? <FormErrors errors={problems} /> : null}
        {startError ? <FormErrors title="Could not start the audit" errors={[{ message: startError.message }]} /> : null}
        <div className="ga-audits-start__main">
        <SelectField
          label="Company"
          required
          value={choices.companyId}
          options={host.companies.map((c) => ({ value: c.id, label: c.name }))}
          onChange={(e) => set({ companyId: e.target.value, locationId: "", auditorId: host.session.userId, personSeenId: "" })}
        />
        {choices.mode === "location" ? locationField : checklistField}
        {choices.mode === "location" ? checklistField : locationField}
        </div>
        <aside className="ga-audits-start__aside" aria-label="Setup details">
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
        {asksPerson ? (
          people === null ? (
            <Spinner label="Loading people seen" />
          ) : (
            <div>
            <SelectField
              label="Person seen"
              required={checklist?.personSeen === "required"}
              placeholder={people.length ? (checklist?.personSeen === "required" ? "Choose a person" : "No one") : "No people seen at this location"}
              value={choices.personSeenId}
              options={people.map((p) => ({ value: p.id, label: p.role ? `${p.name} (${p.role})` : p.name }))}
              error={shown && personProblem ? personProblem : undefined}
              onChange={(e) => set({ personSeenId: e.target.value })}
            />
            {addPerson.button}
            </div>
          )
        ) : null}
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
        </aside>
      </form>
      {addLocation.dialog}
      {addChecklist.dialog}
      {addPerson.dialog}
    </>
  );
}
