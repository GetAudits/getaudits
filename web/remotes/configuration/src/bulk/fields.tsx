import { FormRow, SearchBox, SelectField, TagField, type SelectOption } from "@getaudits/ui-kit";
import { useCallback, useEffect, useMemo, useState } from "react";
import { usePlatformClient } from "../api/client";
import { listHierarchyNodes, listLocations } from "../locations/locationsApi";
import { timeZoneOptions } from "../locations/timeZones";
import { TagPicker } from "../shared/TagPicker";
import { useTagOptions } from "../shared/useTagOptions";
import { people, rolesFor, TIER_LABEL, TIERS } from "../users/usersApi";
import type { LocationChange, UserChange } from "./bulkApi";

const KEEP = "Leave as it is";
/** The option that empties a field; an empty value means leave it. */
const NONE = "none";

/** Choices for a select; null while loading, and a hint when they cannot be read. */
function useOptions(load: (signal: AbortSignal) => Promise<SelectOption[]>) {
  const [state, setState] = useState<{ options: SelectOption[]; hint?: string }>({ options: [], hint: "Loading" });
  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal).then(
      (options) => setState({ options }),
      () => {
        if (!controller.signal.aborted) setState({ options: [], hint: "These choices could not be loaded." });
      },
    );
    return () => controller.abort();
  }, [load]);
  return state;
}

function Tags<C extends { addTags?: string[]; removeTags?: string[] }>({ change, set }: { change: C; set: (part: Partial<C>) => void }) {
  const known = useTagOptions();
  return (
    <FormRow>
      <TagPicker label="Add tags" value={change.addTags ?? []} onChange={(addTags) => set({ addTags } as Partial<C>)} maxTags={20} />
      <TagField
        label="Remove tags"
        value={change.removeTags ?? []}
        options={known.options}
        hint={known.hint}
        onChange={(removeTags) => set({ removeTags } as Partial<C>)}
        maxTags={20}
      />
    </FormRow>
  );
}

/** A select where nothing chosen leaves the field alone and "None" empties it. */
function KeepSelect({ label, value, options, hint, none, onChange }: {
  label: string;
  value: string | null | undefined;
  options: SelectOption[];
  hint?: string;
  /** Text of the option that empties the field, when it can be empty. */
  none?: string;
  onChange: (value: string | null | undefined) => void;
}) {
  return (
    <SelectField
      label={label}
      placeholder={KEEP}
      hint={hint}
      options={none ? [{ value: NONE, label: none }, ...options] : options}
      value={value === null ? NONE : (value ?? "")}
      onChange={(e) => onChange(e.target.value === NONE ? null : e.target.value || undefined)}
    />
  );
}

/** What can change on many locations (FR-032-02). */
export function LocationFields({ change, set }: { change: LocationChange; set: (part: Partial<LocationChange>) => void }) {
  const client = usePlatformClient();
  const nodes = useOptions(
    useCallback(
      async (signal) =>
        (await listHierarchyNodes(client, signal))
          .map((n) => ({ value: n.id, label: `${n.name} (${n.hierarchyType})` }))
          .sort((a, b) => a.label.localeCompare(b.label)),
      [client],
    ),
  );
  const zones = useMemo(() => timeZoneOptions().map((z) => ({ value: z, label: z })), []);
  return (
    <>
      <Tags change={change} set={set} />
      <FormRow>
        <KeepSelect
          label="Place in the hierarchy"
          value={change.hierarchyNodeId}
          options={nodes.options}
          hint={nodes.hint}
          none="Take out of the hierarchy"
          onChange={(hierarchyNodeId) => set({ hierarchyNodeId })}
        />
        <KeepSelect label="Time zone" value={change.timeZone} options={zones} onChange={(timeZone) => set({ timeZone })} />
      </FormRow>
    </>
  );
}

type Place = { id: string; name: string };

/** Finds locations by name on the server, so it works however many there are. */
function LocationSearch({ label, value, onChange }: { label: string; value: string[]; onChange: (ids: string[]) => void }) {
  const client = usePlatformClient();
  const [search, setSearch] = useState("");
  const [found, setFound] = useState<Place[]>([]);
  const [chosen, setChosen] = useState<Place[]>([]);
  useEffect(() => {
    if (!search) {
      setFound([]);
      return;
    }
    const controller = new AbortController();
    listLocations(client, { page: 1, size: 10, search, code: "", tag: "", archived: false }, controller.signal).then(
      (page) => setFound(page.items),
      () => undefined,
    );
    return () => controller.abort();
  }, [client, search]);
  const shown = [...chosen, ...found.filter((f) => !chosen.some((c) => c.id === f.id))];
  function toggle(place: Place, on: boolean) {
    const next = on ? [...chosen, { id: place.id, name: place.name }] : chosen.filter((c) => c.id !== place.id);
    setChosen(next);
    onChange(next.map((c) => c.id));
  }
  return (
    <fieldset className="ga-place-search">
      <legend>{label}</legend>
      <SearchBox label={`Find locations: ${label.toLowerCase()}`} placeholder="Type a name or code" onSearch={setSearch} />
      {search && found.length === 0 ? <p className="ga-hint">No locations match.</p> : null}
      <ul>
        {shown.map((p) => (
          <li key={p.id}>
            <label>
              <input type="checkbox" checked={value.includes(p.id)} onChange={(e) => toggle(p, e.target.checked)} /> {p.name}
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
  );
}

/** What can change on many people (FR-032-02). The licence follows the role. */
export function UserFields({ change, set }: { change: UserChange; set: (part: Partial<UserChange>) => void }) {
  const client = usePlatformClient();
  const roles = useOptions(
    useCallback(
      async (signal) =>
        (await Promise.all(TIERS.map((t) => rolesFor(client, t, signal))))
          .flat()
          .map((r) => ({ value: r.id, label: `${r.name} (${TIER_LABEL[r.licenceType]} licence)` })),
      [client],
    ),
  );
  const managers = useOptions(
    useCallback(async (signal) => (await people(client, signal)).map((p) => ({ value: p.id, label: p.name })), [client]),
  );
  return (
    <>
      <FormRow>
        <KeepSelect
          label="Role"
          value={change.roleId}
          options={roles.options}
          hint={roles.hint ?? "The licence follows the role."}
          onChange={(roleId) => set({ roleId })}
        />
        <KeepSelect
          label="Reports to"
          value={change.reportsToUserId}
          options={managers.options}
          hint={managers.hint}
          none="No one"
          onChange={(reportsToUserId) => set({ reportsToUserId })}
        />
      </FormRow>
      <Tags change={change} set={set} />
      <FormRow>
        <LocationSearch
          label="Make responsible for"
          value={change.addLocations ?? []}
          onChange={(addLocations) => set({ addLocations })}
        />
        <LocationSearch
          label="No longer responsible for"
          value={change.removeLocations ?? []}
          onChange={(removeLocations) => set({ removeLocations })}
        />
      </FormRow>
    </>
  );
}
