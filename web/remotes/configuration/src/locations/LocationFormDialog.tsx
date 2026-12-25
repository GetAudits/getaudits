import { useHost } from "@getaudits/host-contract";
import {
  Button,
  Dialog,
  FormErrors,
  FormRow,
  SelectField,
  TextField,
  type FormError,
  type SelectOption,
} from "@getaudits/ui-kit";
import { useEffect, useId, useMemo, useState, type FormEvent } from "react";
import { isAbort, problemOf } from "../api/errors";
import type { Client } from "../api/generated/client";
import { CODE_PATTERN, NAME_MAX } from "../companies/CompanyFormDialog";
import { listHierarchyNodes, type HierarchyNodeOut, type LocationIn, type LocationOut } from "./locationsApi";
import { AddHere } from "@getaudits/ui-parts/add-here";
import { TagPicker } from "../shared/TagPicker";
import { defaultTimeZone, isValidTimeZone, timeZoneOptions } from "./timeZones";

/** Limits from services/platform/src/getaudits_platform/schemas/locations.py. */
const TEXT_MAX = 200;
const TAG_MAX = 50;
const TAGS_MAX = 50;

const TEXT_FIELDS = ["street", "city", "state", "postcode", "country"] as const;
type TextFieldKey = (typeof TEXT_FIELDS)[number];
type Field = "name" | "code" | "companyId" | "tags" | TextFieldKey | "latitude" | "longitude" | "timeZone" | "hierarchyNodeId";
const FIELDS: Field[] = [
  "name",
  "code",
  "companyId",
  "tags",
  ...TEXT_FIELDS,
  "latitude",
  "longitude",
  "timeZone",
  "hierarchyNodeId",
];

type Values = Record<Exclude<Field, "tags">, string> & { tags: string[] };
type Errors = Partial<Record<Field, string>>;

const LABELS: Record<TextFieldKey, string> = {
  street: "Street",
  city: "City",
  state: "State or region",
  postcode: "Postcode",
  country: "Country",
};

/** Server error codes that belong to one field (services/platform routes/locations.py). */
const CODE_FIELD: Record<string, Field> = {
  duplicate_code: "code",
  unknown_company: "companyId",
  company_archived: "companyId",
  unknown_hierarchy_node: "hierarchyNodeId",
};

function initialValues(location: LocationOut | undefined, companyId: string): Values {
  const text = (v: string | null | undefined) => v ?? "";
  return {
    name: text(location?.name),
    code: text(location?.code),
    companyId: location?.companyId ?? companyId,
    tags: location?.tags ?? [],
    street: text(location?.street),
    city: text(location?.city),
    state: text(location?.state),
    postcode: text(location?.postcode),
    country: text(location?.country),
    latitude: location?.latitude == null ? "" : String(location.latitude),
    longitude: location?.longitude == null ? "" : String(location.longitude),
    timeZone: location?.timeZone ?? defaultTimeZone(),
    hierarchyNodeId: location?.hierarchyNodeId ?? "",
  };
}

/** Parses a coordinate; undefined when blank, NaN when not a number in range. */
function coordinate(text: string, limit: number): number | undefined {
  const trimmed = text.trim();
  if (!trimmed) return undefined;
  const value = Number(trimmed);
  return Number.isFinite(value) && Math.abs(value) <= limit ? value : Number.NaN;
}

function check(values: Values, savedZone: string | undefined): Errors {
  const errors: Errors = {};
  const name = values.name.trim();
  if (!name) errors.name = "Enter a name.";
  else if (name.length > NAME_MAX) errors.name = `Use at most ${NAME_MAX} characters.`;
  const code = values.code.trim();
  if (code && !CODE_PATTERN.test(code)) {
    errors.code = "Use letters, digits, dot, dash or underscore, up to 50 characters, starting with a letter or digit.";
  }
  if (!values.companyId) errors.companyId = "Choose a company.";
  if (values.tags.length > TAGS_MAX) errors.tags = `Use at most ${TAGS_MAX} tags.`;
  else if (values.tags.some((t) => t.trim().length > TAG_MAX)) errors.tags = `Each tag can have at most ${TAG_MAX} characters.`;
  for (const f of TEXT_FIELDS) {
    if (values[f].trim().length > TEXT_MAX) errors[f] = `Use at most ${TEXT_MAX} characters.`;
  }
  const lat = coordinate(values.latitude, 90);
  const lon = coordinate(values.longitude, 180);
  if (Number.isNaN(lat)) errors.latitude = "Enter a latitude between -90 and 90.";
  if (Number.isNaN(lon)) errors.longitude = "Enter a longitude between -180 and 180.";
  if (!errors.latitude && !errors.longitude && (lat === undefined) !== (lon === undefined)) {
    const message = "Enter both latitude and longitude, or neither.";
    if (lat === undefined) errors.latitude = message;
    else errors.longitude = message;
  }
  if (!values.timeZone) errors.timeZone = "Choose a time zone.";
  else if (values.timeZone !== savedZone && !isValidTimeZone(values.timeZone)) {
    errors.timeZone = "Choose a time zone from the list.";
  }
  return errors;
}

function toBody(values: Values): LocationIn {
  const orNull = (v: string) => v.trim() || null;
  return {
    name: values.name.trim(),
    code: orNull(values.code),
    companyId: values.companyId,
    tags: values.tags.map((t) => t.trim()).filter(Boolean),
    street: orNull(values.street),
    city: orNull(values.city),
    state: orNull(values.state),
    postcode: orNull(values.postcode),
    country: orNull(values.country),
    latitude: coordinate(values.latitude, 90) ?? null,
    longitude: coordinate(values.longitude, 180) ?? null,
    timeZone: values.timeZone,
    hierarchyNodeId: values.hierarchyNodeId || null,
  };
}

type Nodes = { state: "loading" } | { state: "failed" } | { state: "ready"; nodes: HierarchyNodeOut[] };

export type LocationFormDialogProps = {
  client: Client;
  /** The location to edit; omit to create one. */
  location?: LocationOut;
  /** The company a new location belongs to, fixed by the screen that opened this (024). */
  companyId?: string;
  onClose: () => void;
  /** Sends the form; throw ApiFailure to show the server's reason in the dialog. */
  onSubmit: (body: LocationIn) => Promise<void>;
};

/** Create or edit a location. The server checks every rule again. */
export function LocationFormDialog({ client, location, companyId, onClose, onSubmit }: LocationFormDialogProps) {
  const host = useHost();
  const { company, companies } = host;
  const editing = location !== undefined;
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const fieldId = (f: Field) => `location-${f}-${ids}`;
  const [values, setValues] = useState<Values>(() => initialValues(location, companyId ?? company.id));
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [nodes, setNodes] = useState<Nodes>({ state: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    listHierarchyNodes(client, controller.signal).then(
      (list) => setNodes({ state: "ready", nodes: list }),
      (err: unknown) => {
        if (!isAbort(err)) setNodes({ state: "failed" });
      },
    );
    return () => controller.abort();
  }, [client]);

  const companyOptions = useMemo<SelectOption[]>(() => {
    const options = companies.map((c) => ({ value: c.id, label: c.name }));
    if (location && !companies.some((c) => c.id === location.companyId)) {
      options.unshift({ value: location.companyId, label: "Current company (not in your list)" });
    }
    return options;
  }, [companies, location]);

  const nodeOptions = useMemo<SelectOption[]>(() => {
    const list = nodes.state === "ready" ? [...nodes.nodes] : [];
    list.sort((a, b) => a.name.localeCompare(b.name) || a.hierarchyType.localeCompare(b.hierarchyType));
    const options = list.map((n) => ({ value: n.id, label: `${n.name} (${n.hierarchyType})` }));
    const saved = location?.hierarchyNodeId;
    if (saved && nodes.state === "ready" && !list.some((n) => n.id === saved)) {
      options.unshift({ value: saved, label: "Current node (no longer active)" });
    }
    return options;
  }, [nodes, location]);

  const zones = useMemo(() => timeZoneOptions(location?.timeZone).map((z) => ({ value: z, label: z })), [location]);

  function set<K extends keyof Values>(field: K, value: Values[K]): void {
    setValues((v) => ({ ...v, [field]: value }));
  }

  async function submit(e: FormEvent<HTMLFormElement>): Promise<void> {
    e.preventDefault();
    if (busy) return;
    setFormError(null);
    const found = check(values, location?.timeZone);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    setBusy(true);
    try {
      await onSubmit(toBody(values));
    } catch (err) {
      const p = problemOf(err);
      const fromServer: Errors = {};
      for (const f of FIELDS) {
        if (p.fieldErrors[f]) fromServer[f] = p.fieldErrors[f];
      }
      const owner = CODE_FIELD[p.code];
      if (owner) fromServer[owner] = p.message;
      setErrors(fromServer);
      setFormError(Object.keys(fromServer).length > 0 ? null : p.message);
      setBusy(false);
    }
  }

  const summary: FormError[] = FIELDS.filter((f) => errors[f]).map((f) => ({ field: fieldId(f), message: errors[f]! }));
  if (formError) summary.push({ message: formError });
  const formId = `location-form-${ids}`;

  const nodeHint =
    nodes.state === "failed"
      ? "Could not load hierarchy nodes. You can save without one."
      : nodes.state === "loading"
        ? "Loading hierarchy nodes."
        : "Where the location sits in your organisation, for reports and access.";

  return (
    <Dialog
      open
      size="lg"
      title={editing ? "Edit location" : "Add location"}
      onClose={onClose}
      dismissDisabled={busy}
      footer={
        <>
          <Button onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} variant="primary" loading={busy}>
            {editing ? "Save changes" : "Create location"}
          </Button>
        </>
      }
    >
      <form id={formId} noValidate onSubmit={(e) => void submit(e)}>
        <FormErrors errors={summary} />
        <FormRow>
          <TextField
            id={fieldId("name")}
            label="Name"
            required
            maxLength={NAME_MAX}
            value={values.name}
            error={errors.name}
            onChange={(e) => set("name", e.target.value)}
          />
          <TextField
            id={fieldId("code")}
            label="Code"
            hint={editing ? "Leave as is to keep the current code." : "Leave blank to have one generated."}
            maxLength={50}
            value={values.code}
            error={errors.code}
            onChange={(e) => set("code", e.target.value)}
          />
        </FormRow>
        <FormRow>
          <SelectField
            id={fieldId("companyId")}
            label="Company"
            required
            options={companyOptions}
            value={values.companyId}
            disabled={companyId !== undefined}
            error={errors.companyId}
            onChange={(e) => set("companyId", e.target.value)}
          />
          <SelectField
            id={fieldId("hierarchyNodeId")}
            label="Hierarchy node"
            placeholder="None"
            options={nodeOptions}
            disabled={nodes.state !== "ready"}
            hint={nodeHint}
            value={values.hierarchyNodeId}
            error={errors.hierarchyNodeId}
            onChange={(e) => set("hierarchyNodeId", e.target.value)}
          />
        </FormRow>
        {nodes.state === "ready" ? (
          <AddHere
            host={host}
            kind="hierarchyNode"
            load={() => import("../add/AddNode")}
            onAdded={(item) => {
              const made = { id: item.id, name: item.name, hierarchyType: item.detail?.hierarchyType ?? "" } as HierarchyNodeOut;
              setNodes((n) => (n.state === "ready" ? { state: "ready", nodes: [...n.nodes, made] } : n));
              set("hierarchyNodeId", item.id);
            }}
          />
        ) : null}
        <TagPicker
          id={fieldId("tags")}
          label="Tags"
          hint={"Choose tags from the catalogue; press Enter after each."}
          maxTags={TAGS_MAX}
          value={values.tags}
          error={errors.tags}
          onChange={(tags) => set("tags", tags)}
        />
        <TextField
          id={fieldId("street")}
          label={LABELS.street}
          maxLength={TEXT_MAX}
          autoComplete="street-address"
          value={values.street}
          error={errors.street}
          onChange={(e) => set("street", e.target.value)}
        />
        <FormRow columns={2}>
          {(["city", "state", "postcode", "country"] as const).map((f) => (
            <TextField
              key={f}
              id={fieldId(f)}
              label={LABELS[f]}
              maxLength={TEXT_MAX}
              value={values[f]}
              error={errors[f]}
              onChange={(e) => set(f, e.target.value)}
            />
          ))}
        </FormRow>
        <FormRow columns={3}>
          <TextField
            id={fieldId("latitude")}
            label="Latitude"
            hint="-90 to 90"
            inputMode="decimal"
            value={values.latitude}
            error={errors.latitude}
            onChange={(e) => set("latitude", e.target.value)}
          />
          <TextField
            id={fieldId("longitude")}
            label="Longitude"
            hint="-180 to 180"
            inputMode="decimal"
            value={values.longitude}
            error={errors.longitude}
            onChange={(e) => set("longitude", e.target.value)}
          />
          <SelectField
            id={fieldId("timeZone")}
            label="Time zone"
            required
            hint="Audit times at this location are shown in this zone."
            placeholder="Choose a time zone"
            options={zones}
            value={values.timeZone}
            error={errors.timeZone}
            onChange={(e) => set("timeZone", e.target.value)}
          />
        </FormRow>
      </form>
    </Dialog>
  );
}
