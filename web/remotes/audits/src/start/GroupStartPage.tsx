import { useCan, useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, FormErrors, PageHeader, SelectField, SettingsSection, Spinner, TextField, type FormError } from "@getaudits/ui-kit";
import { useAddInPlace } from "@getaudits/ui-parts/add";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useAuditsClient, usePlatformClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import {
  peopleAtLocationApiAuditsPeopleSeenAtLocationLocationIdGet,
  startableApiAuditsChecklistsStartableGet,
  startableGroupsApiAuditsGroupAuditsStartableGet,
  startGroupApiAuditsGroupAuditsGroupIdStartPost,
} from "../api/generated/audits/sdk.gen";
import type { GroupAuditOut, PersonSeenOut } from "../api/generated/audits/types.gen";
import type { AuditPicksOut } from "../api/generated/platform/types.gen";
import { auditPicksApiPlatformAuditPicksGet, auditSetupApiPlatformAuditSetupGet } from "../api/generated/platform/sdk.gen";
import { governanceOf, positionFor } from "../shared/governance";
import { SetupInput } from "./SetupInput";
import {
  personSeenProblem,
  setupAnswers,
  setupDefault,
  setupErrors,
  todayIn,
  type SetupField,
  type SetupValue,
  type StartableChecklist,
} from "./startModel";

/** The strictest person seen setting among the group's checklists (FR-009-26, FR-009-28). */
export function groupPersonSeen(group: GroupAuditOut | undefined): StartableChecklist["personSeen"] {
  const settings = group?.checklists.map((c) => c.personSeen ?? "off") ?? [];
  if (settings.includes("required")) return "required";
  if (settings.includes("optional")) return "optional";
  return "off";
}

/** Setup fields of every checklist in the group, each once, in the order first met. */
export function mergeFields(lists: SetupField[][]): SetupField[] {
  const seen = new Map<string, SetupField>();
  for (const list of lists) for (const f of list) if (!seen.has(f.id)) seen.set(f.id, f);
  return [...seen.values()];
}

export type GroupStartPageProps = { root: string };

/**
 * Start a group audit (FR-009-28): one audit per checklist of the group at a location, all
 * started together and linked by a group reference. The caller is the auditor of each.
 */
export function GroupStartPage({ root }: GroupStartPageProps) {
  const host = useHost();
  const audits = useAuditsClient();
  const platform = usePlatformClient();
  const navigate = useNavigate();
  const [companyId, setCompanyId] = useState(host.company.id);
  const [locationId, setLocationId] = useState("");
  const [groupId, setGroupId] = useState("");
  const [auditDate, setAuditDate] = useState("");
  const [dateChosen, setDateChosen] = useState(false);
  const [personSeenId, setPersonSeenId] = useState("");
  const [setup, setSetup] = useState<Record<string, SetupValue>>({});
  const [picks, setPicks] = useState<AuditPicksOut | null>(null);
  const [checklists, setChecklists] = useState<StartableChecklist[] | null>(null);
  const [groups, setGroups] = useState<GroupAuditOut[] | null>(null);
  const [people, setPeople] = useState<PersonSeenOut[] | null>(null);
  const [fields, setFields] = useState<SetupField[]>([]);
  const [loadError, setLoadError] = useState<ApiProblem | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [shown, setShown] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<ApiProblem | null>(null);
  const [groupsKey, setGroupsKey] = useState(0);
  const [peopleKey, setPeopleKey] = useState(0);
  const picksFor = useRef("");
  const fail = (err: unknown) => {
    if (!isAbort(err)) setLoadError(problemOf(err));
  };

  useEffect(() => {
    const abort = new AbortController();
    setLoadError(null);
    // Read again after an addition, the page keeps showing what it has.
    if (picksFor.current !== companyId) setPicks(null);
    picksFor.current = companyId;
    unwrap(auditPicksApiPlatformAuditPicksGet({ client: platform, signal: abort.signal, query: { companyId } })).then(setPicks, fail);
    unwrap(startableApiAuditsChecklistsStartableGet({ client: audits, signal: abort.signal })).then(setChecklists, fail);
    return () => abort.abort();
  }, [platform, audits, companyId, reloadKey]);

  const location = picks?.locations.find((l) => l.id === locationId);
  const group = groups?.find((g) => g.id === groupId);
  const personSetting = groupPersonSeen(group);
  const asksPerson = personSetting !== "off";

  useEffect(() => {
    if (location && !dateChosen) setAuditDate(todayIn(location.timeZone));
  }, [location, dateChosen]);

  useEffect(() => {
    setGroups(null);
    if (!location) return;
    const abort = new AbortController();
    unwrap(
      startableGroupsApiAuditsGroupAuditsStartableGet({ client: audits, signal: abort.signal, query: { locationId: location.id, companyId } }),
    ).then(setGroups, fail);
    return () => abort.abort();
  }, [audits, location, companyId, groupsKey]);

  useEffect(() => {
    setPeople(null);
    if (!location || !asksPerson) return;
    const abort = new AbortController();
    unwrap(
      peopleAtLocationApiAuditsPeopleSeenAtLocationLocationIdGet({ client: audits, signal: abort.signal, path: { location_id: location.id } }),
    ).then(setPeople, fail);
    return () => abort.abort();
  }, [audits, location, asksPerson, peopleKey]);

  // Setup fields that apply to any checklist of the group; the answers go with every audit.
  useEffect(() => {
    setFields([]);
    if (!location || !group || !checklists) return;
    const abort = new AbortController();
    const members = group.checklists
      .map((g) => checklists.find((c) => c.id === g.id))
      .filter((c): c is StartableChecklist => c !== undefined);
    Promise.all(
      members.map((c) =>
        unwrap(
          auditSetupApiPlatformAuditSetupGet({
            client: platform,
            signal: abort.signal,
            query: { checklistId: c.id, locationId: location.id, departmentIds: c.departmentIds, tagIds: c.tagIds },
          }),
        ).then((out) => out.fields),
      ),
    ).then((lists) => {
      const merged = mergeFields(lists);
      setFields(merged);
      setSetup((s) => {
        const next = { ...s };
        for (const f of merged) if (!(f.id in next)) next[f.id] = setupDefault(f);
        return next;
      });
    }, fail);
    return () => abort.abort();
  }, [platform, location, group, checklists]);

  const company = host.companies.find((c) => c.id === companyId);
  const errors = setupErrors(fields, setup);
  const personProblem = asksPerson && people ? personSeenProblem(personSetting, personSeenId, people) : null;
  const problems: FormError[] = [];
  if (!location) problems.push({ message: "Choose a location" });
  if (location && !group) problems.push({ message: "Choose a group audit" });
  if (personProblem) problems.push({ message: personProblem });
  for (const message of Object.values(errors)) problems.push({ message });

  const start = async () => {
    setShown(true);
    if (problems.length || !location || !group || !company) return;
    setStarting(true);
    setStartError(null);
    try {
      const position = await positionFor(governanceOf(host.session).captureAtStart);
      const run = await unwrap(
        startGroupApiAuditsGroupAuditsGroupIdStartPost({
          client: audits,
          path: { group_id: group.id },
          body: {
            companyId,
            companyName: company.name,
            location: { id: location.id, code: location.code ?? "", name: location.name, timeZone: location.timeZone },
            auditDate: auditDate || null,
            personSeenId: asksPerson && personSeenId ? personSeenId : null,
            setup: setupAnswers(fields, setup),
            ...(position ? { position } : {}),
          },
        }),
      );
      navigate(`${root}groups/${run.groupRef}`);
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
    props: { companyId },
    onAdded: (item) => {
      setLocationId(item.id);
      setGroupId("");
      setPersonSeenId("");
      setReloadKey((k) => k + 1);
    },
  });
  const addGroup = useAddInPlace(host, {
    allowed: useCan("group_audit:portal:create"),
    remote: "configuration",
    exposed: "AddGroupAudit",
    label: "Add group audit",
    onAdded: (item) => {
      setGroupId(item.id);
      setPersonSeenId("");
      setGroupsKey((k) => k + 1);
    },
  });
  const addPerson = useAddInPlace(host, {
    allowed: useCan("person_seen:portal:create"),
    remote: "configuration",
    exposed: "AddPersonSeen",
    label: "Add person seen",
    props: { locationId },
    onAdded: (item) => {
      setPersonSeenId(item.id);
      setPeopleKey((k) => k + 1);
    },
  });

  const header = <PageHeader title="Start a group audit" description="Several checklists in one visit, sent as one combined report." actions={<Link className="ga-button ga-button--secondary" to={`${root}start`}>Start a single audit</Link>} />;
  if (loadError) {
    return (
      <>
        {header}
        <ErrorPanel title="Could not load the start screen" message={loadError.message} code={loadError.code} onRetry={() => setReloadKey((k) => k + 1)} />
      </>
    );
  }
  if (!picks || !checklists) return <Spinner label="Loading" />;

  return (
    <>
      {header}
      <form
        className="ga-audits-start ga-audits-start--sections"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void start();
        }}
      >
        {shown && problems.length ? <FormErrors errors={problems} /> : null}
        {startError ? <FormErrors title="Could not start the group audit" errors={[{ message: startError.message }]} /> : null}
        <SettingsSection title="Where and what">
        <SelectField
          label="Company"
          required
          value={companyId}
          options={host.companies.map((c) => ({ value: c.id, label: c.name }))}
          onChange={(e) => {
            setCompanyId(e.target.value);
            setLocationId("");
            setGroupId("");
            setPersonSeenId("");
          }}
        />
        <SelectField
          label="Location"
          required
          placeholder={picks.locations.length ? "Choose a location" : "No locations available"}
          value={locationId}
          options={picks.locations.map((l) => ({ value: l.id, label: l.code ? `${l.name} (${l.code})` : l.name }))}
          onChange={(e) => {
            setLocationId(e.target.value);
            setGroupId("");
            setPersonSeenId("");
          }}
          hint={!picks.locations.length && !addLocation.button ? "Ask an administrator to add a location." : undefined}
        />
        {addLocation.button}
        {location ? (
          groups === null ? (
            <Spinner label="Loading group audits" />
          ) : groups.length === 0 ? (
            <EmptyState title="No group audits" description={`No group audit can be started at this location.${addGroup.button ? "" : " Ask an administrator to add one."}`} />
          ) : (
            <SelectField
              label="Group audit"
              required
              placeholder="Choose a group audit"
              value={groupId}
              options={groups.map((g) => ({ value: g.id, label: g.name }))}
              onChange={(e) => {
                setGroupId(e.target.value);
                setPersonSeenId("");
              }}
            />
          )
        ) : null}
        {location ? addGroup.button : null}
        </SettingsSection>
        {group ? (
          <SettingsSection title="Checklists in this group" help="Starts one audit for each, in this order.">
            <ol className="ga-audits-start__order">
              {group.checklists.map((c) => (
                <li key={c.id}>{c.name}</li>
              ))}
            </ol>
          </SettingsSection>
        ) : null}
        <SettingsSection title="When and who">
        <TextField
          label="Date"
          type="date"
          required
          value={auditDate}
          hint={location ? `Today at ${location.name} is ${todayIn(location.timeZone)}.` : undefined}
          onChange={(e) => {
            setAuditDate(e.target.value);
            setDateChosen(true);
          }}
        />
        {asksPerson ? (
          people === null ? (
            <Spinner label="Loading people seen" />
          ) : (
            <SelectField
              label="Person seen"
              required={personSetting === "required"}
              hint="Recorded on the checklists of the group that ask for it."
              placeholder={people.length ? (personSetting === "required" ? "Choose a person" : "No one") : "No people seen at this location"}
              value={personSeenId}
              options={people.map((p) => ({ value: p.id, label: p.role ? `${p.name} (${p.role})` : p.name }))}
              error={shown && personProblem ? personProblem : undefined}
              onChange={(e) => setPersonSeenId(e.target.value)}
            />
          )
        ) : null}
        {asksPerson ? addPerson.button : null}
        </SettingsSection>
        {fields.length ? (
          <SettingsSection title="Setup">
            {fields.map((f) => (
              <SetupInput
                key={f.id}
                field={f}
                value={setup[f.id]}
                error={shown ? errors[f.id] : undefined}
                onChange={(value) => setSetup((s) => ({ ...s, [f.id]: value }))}
              />
            ))}
          </SettingsSection>
        ) : null}
        <div className="ga-save-bar">
          <Button type="submit" disabled={starting}>
            {starting ? "Starting" : "Start group audit"}
          </Button>
        </div>
      </form>
      {addLocation.dialog}
      {addGroup.dialog}
      {addPerson.dialog}
    </>
  );
}
