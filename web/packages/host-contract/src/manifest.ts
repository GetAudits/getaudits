import type { LicenceType } from "./types";

/** `/remotes.json`: which remotes the host loads, at which version. */
export type RemoteEntry = {
  name: string;
  version: string;
  /** Absolute URL of the remote's `mf-manifest.json`. */
  entry: string;
  label: string;
  /** Route segment under the host, for example `configuration`. */
  path: string;
  requires?: { anyFeature?: string[]; licences?: LicenceType[] };
  /** Side menu group (014 T5); a remote without one is listed under "More". */
  group?: MenuGroup;
  /** Icon name from the UI kit icon set, shown in the side menu (014 T5). */
  icon?: string;
  /** The module's pages, listed under it in the side menu (017 FR-017-01). */
  pages?: RemotePage[];
};

/**
 * One page of a module (017 A1): `path` under the module (may hold slashes, empty for the
 * module's own index), shown when the user holds any of `anyAction` (none listed: everyone), or
 * only to the account owner with `ownerOnly`.
 */
export type RemotePage = { path: string; label: string; anyAction?: string[]; ownerOnly?: boolean };

/** Side menu groups, in the order the menu shows them (014 FR-014-04). */
export const MENU_GROUPS = ["operate", "setup", "insights"] as const;
export type MenuGroup = (typeof MENU_GROUPS)[number];

export type RemotesManifest = { schema: 1; remotes: RemoteEntry[] };

export const MANIFEST_SCHEMA_VERSION = 1;

const NAME = "^[a-z][a-z0-9-]*$";
const PATH = "^[a-z][a-z0-9-]*$";
const SEMVER = "^\\d+\\.\\d+\\.\\d+(-[0-9A-Za-z.-]+)?$";
const LICENCES: LicenceType[] = ["FULL", "LITE", "GUEST"];
const ICON = "^[a-z][a-z0-9-]*$";
const PAGE_PATH = "^$|^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*$";

/** JSON Schema (draft 2020-12) for `/remotes.json`; `validateRemotesManifest` enforces the same. */
export const remotesManifestSchema = {
  $schema: "https://json-schema.org/draft/2020-12/schema",
  $id: "https://getaudits/schemas/remotes.json",
  title: "GetAudits remotes manifest",
  type: "object",
  additionalProperties: false,
  required: ["schema", "remotes"],
  properties: {
    schema: { const: MANIFEST_SCHEMA_VERSION },
    remotes: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        required: ["name", "version", "entry", "label", "path"],
        properties: {
          name: { type: "string", pattern: NAME },
          version: { type: "string", pattern: SEMVER },
          entry: { type: "string", format: "uri", description: "https, or http on localhost" },
          label: { type: "string", minLength: 1 },
          path: { type: "string", pattern: PATH },
          requires: {
            type: "object",
            additionalProperties: false,
            properties: {
              anyFeature: { type: "array", items: { type: "string", minLength: 1 } },
              licences: { type: "array", items: { enum: LICENCES } },
            },
          },
          group: { enum: MENU_GROUPS },
          icon: { type: "string", pattern: ICON },
          pages: {
            type: "array",
            items: {
              type: "object",
              additionalProperties: false,
              required: ["path", "label"],
              properties: {
                path: { type: "string", pattern: PAGE_PATH },
                label: { type: "string", minLength: 1 },
                anyAction: { type: "array", items: { type: "string", minLength: 1 } },
                ownerOnly: { type: "boolean" },
              },
            },
          },
        },
      },
    },
  },
} as const;

export type ManifestResult =
  | { ok: true; manifest: RemotesManifest }
  | { ok: false; errors: string[] };

const REMOTE_KEYS = new Set(["name", "version", "entry", "label", "path", "requires", "group", "icon", "pages"]);
const PAGE_KEYS = new Set(["path", "label", "anyAction", "ownerOnly"]);

function checkPages(pages: unknown, at: string, errors: string[]): void {
  if (!Array.isArray(pages)) {
    errors.push(`${at}.pages must be a list`);
    return;
  }
  const seen = new Set<string>();
  pages.forEach((p, i) => {
    const here = `${at}.pages[${i}]`;
    if (!isObject(p)) {
      errors.push(`${here} must be an object`);
      return;
    }
    for (const key of Object.keys(p)) if (!PAGE_KEYS.has(key)) errors.push(`${here}.${key} is not allowed`);
    if (typeof p.path !== "string" || !new RegExp(PAGE_PATH).test(p.path)) errors.push(`${here}.path has a bad format`);
    else if (seen.has(p.path)) errors.push(`${at}.pages path "${p.path}" is listed twice`);
    else seen.add(p.path);
    if (typeof p.label !== "string" || p.label.length === 0) errors.push(`${here}.label must be text`);
    if (p.anyAction !== undefined && !(Array.isArray(p.anyAction) && p.anyAction.every((a) => typeof a === "string" && a))) {
      errors.push(`${here}.anyAction must be a list of actions`);
    }
    if (p.ownerOnly !== undefined && typeof p.ownerOnly !== "boolean") errors.push(`${here}.ownerOnly must be true or false`);
  });
}
const REQUIRES_KEYS = new Set(["anyFeature", "licences"]);

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function entryAllowed(value: string): boolean {
  try {
    const url = new URL(value);
    if (url.protocol === "https:") return true;
    return url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname);
  } catch {
    return false;
  }
}

function checkRemote(r: unknown, at: string, errors: string[]): void {
  if (!isObject(r)) {
    errors.push(`${at} must be an object`);
    return;
  }
  for (const key of Object.keys(r)) if (!REMOTE_KEYS.has(key)) errors.push(`${at}.${key} is not allowed`);
  const text = (key: string, pattern?: string): void => {
    const v = r[key];
    if (v === undefined) errors.push(`${at}.${key} is required`);
    else if (typeof v !== "string" || v.length === 0) errors.push(`${at}.${key} must be text`);
    else if (pattern && !new RegExp(pattern).test(v)) errors.push(`${at}.${key} has a bad format`);
  };
  text("name", NAME);
  text("version", SEMVER);
  text("entry");
  text("label");
  text("path", PATH);
  if (typeof r.entry === "string" && r.entry && !entryAllowed(r.entry)) {
    errors.push(`${at}.entry must be an https URL (http only on localhost)`);
  }
  if (r.group !== undefined && !(MENU_GROUPS as readonly unknown[]).includes(r.group)) {
    errors.push(`${at}.group must be operate, setup or insights`);
  }
  if (r.icon !== undefined) {
    if (typeof r.icon !== "string" || !new RegExp(ICON).test(r.icon)) errors.push(`${at}.icon has a bad format`);
  }
  if (r.pages !== undefined) checkPages(r.pages, at, errors);
  if (r.requires === undefined) return;
  if (!isObject(r.requires)) {
    errors.push(`${at}.requires must be an object`);
    return;
  }
  for (const key of Object.keys(r.requires)) {
    if (!REQUIRES_KEYS.has(key)) errors.push(`${at}.requires.${key} is not allowed`);
  }
  const { anyFeature, licences } = r.requires;
  if (anyFeature !== undefined && !(Array.isArray(anyFeature) && anyFeature.every((f) => typeof f === "string" && f))) {
    errors.push(`${at}.requires.anyFeature must be a list of feature keys`);
  }
  if (licences !== undefined && !(Array.isArray(licences) && licences.every((l) => LICENCES.includes(l)))) {
    errors.push(`${at}.requires.licences must list FULL, LITE or GUEST`);
  }
}

/** Check a parsed `/remotes.json`. Names and paths must be unique. */
export function validateRemotesManifest(data: unknown): ManifestResult {
  const errors: string[] = [];
  if (!isObject(data)) return { ok: false, errors: ["manifest must be an object"] };
  for (const key of Object.keys(data)) {
    if (key !== "schema" && key !== "remotes") errors.push(`${key} is not allowed`);
  }
  if (data.schema === undefined) errors.push("schema is required");
  else if (data.schema !== MANIFEST_SCHEMA_VERSION) errors.push(`schema ${String(data.schema)} is unknown`);
  if (!Array.isArray(data.remotes)) {
    errors.push("remotes must be a list");
  } else {
    data.remotes.forEach((r, i) => checkRemote(r, `remotes[${i}]`, errors));
    for (const key of ["name", "path"] as const) {
      const seen = new Set<string>();
      for (const r of data.remotes) {
        const v = isObject(r) ? r[key] : undefined;
        if (typeof v !== "string") continue;
        if (seen.has(v)) errors.push(`remote ${key} "${v}" is listed twice`);
        seen.add(v);
      }
    }
  }
  return errors.length ? { ok: false, errors } : { ok: true, manifest: data as RemotesManifest };
}
