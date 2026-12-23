import type { ApiClient } from "@getaudits/host-contract";
import type { ChecklistOut, DraftOut, FavouriteOut, VersionContentOut } from "../src/api/generated/forms/types.gen";
import FIELD_TYPES from "./fieldTypes.json";

export type Call = { method: string; path: string; query: URLSearchParams; body: Record<string, unknown> };

export const T0 = "2026-12-01T09:00:00Z";
export const hex = (n: number) => n.toString(16).padStart(32, "0");
export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
export const problem = (status: number, code: string, message: string, details: unknown = null) =>
  json(status, { error: { code, message, details, requestId: "req-test" } });

export const DEPT_KITCHEN = hex(901);
export const DEPT_POOL = hex(902);
export const TAG_DAILY = hex(911);
export const ME = "00000000000000000000000000000d01"; // the fake host's user
export const PERSON_GRACE = hex(931);
export const ROLE_MANAGER = hex(941);
/** 019: people and roles a question may email when it fails. */
export const CHECKLIST_PICKS = {
  users: [{ id: PERSON_GRACE, name: "Grace Hopper" }],
  roles: [{ id: ROLE_MANAGER, name: "Site manager" }],
};
export const PICTURE_LINK = "https://files.example.test/picture.png";

export const LOOKUPS = {
  tags: [{ id: TAG_DAILY, name: "Daily", categoryId: hex(920), categoryName: "Frequency" }],
  departments: [
    { id: DEPT_KITCHEN, name: "Kitchen" },
    { id: DEPT_POOL, name: "Pool" },
  ],
};

export function checklist(n: number, over: Partial<ChecklistOut> = {}): ChecklistOut {
  return {
    id: hex(n),
    name: `Checklist ${n}`,
    description: "",
    tagIds: [],
    departmentIds: [],
    ownerUserId: ME,
    ownerName: "Dev User",
    status: "draft",
    archived: false,
    inUse: false,
    publishedVersion: null,
    questionCount: 0,
    sectionCount: 1,
    maxScore: 0,
    createdAt: T0,
    updatedAt: T0,
    ...over,
  };
}

export function draftOf(c: ChecklistOut): DraftOut {
  const qid = hex(5000 + Number.parseInt(c.id, 16));
  return {
    checklistId: c.id,
    versionId: hex(6000),
    hasDraft: true,
    revision: 3,
    updatedAt: T0,
    content: {
      scoring: true,
      pages: [
        {
          id: hex(7001),
          title: "Page 1",
          sections: [
            {
              id: hex(7002),
              title: "Floors",
              help: "",
              subsections: [],
              questions: [
                {
                  id: qid,
                  type: "single-choice",
                  text: "Is the floor clean?",
                  help: "",
                  required: true,
                  options: [
                    { id: hex(7010), label: "Yes", colour: "green", score: 1, na: false, failed: false },
                    { id: hex(7011), label: "No", colour: "red", score: 0, na: false, failed: true },
                  ],
                },
              ],
            },
          ],
        },
      ],
    },
  };
}

/** A fake forms service plus the platform lookups, behind the host's API client. */
export function fakeForms(initial: ChecklistOut[]) {
  const rows = [...initial];
  const calls: Call[] = [];
  const failures: { method: string; prefix: string; response: () => Response }[] = [];
  let next = 100;
  const drafts = new Map<string, DraftOut>();
  const favourites: FavouriteOut[] = [];
  const versions = new Map<string, VersionContentOut[]>();
  type Q = { id: string; type: string; text?: string; options?: unknown[] };
  type S = { id: string; title?: string; questions?: Q[]; subsections?: S[] };
  type C = { pages: { id: string; sections?: S[] }[] };
  /** The fake's publish check: every question needs text and choice questions two answers. */
  const problemsOf = (content: C) => {
    const out: Record<string, unknown>[] = [];
    for (const page of content.pages) {
      const boxes = (page.sections ?? []).flatMap((s) => [s, ...(s.subsections ?? [])]);
      for (const box of boxes) {
        for (const q of box.questions ?? []) {
          const at = { pageId: page.id, sectionId: box.id, questionId: q.id };
          if (!q.text) out.push({ code: "no_text", message: "Enter the question", ...at });
          if (["dropdown", "single-choice", "multiple-choice"].includes(q.type) && (q.options ?? []).length < 2) {
            out.push({ code: "too_few_options", message: "Add at least two answers", ...at });
          }
        }
      }
    }
    return out;
  };
  const archivedFavourites = new Set<string>();
  const draftFor = (row: ChecklistOut): DraftOut => {
    if (!drafts.has(row.id)) drafts.set(row.id, draftOf(row));
    return drafts.get(row.id)!;
  };

  function find(id: string): ChecklistOut | undefined {
    return rows.find((r) => r.id === id);
  }

  function handle(call: Call): Response {
    const { method, path, query, body } = call;
    const failure = failures.findIndex((f) => f.method === method && path.startsWith(f.prefix));
    if (failure >= 0) return failures.splice(failure, 1)[0]!.response();
    if (method === "GET" && path === "/api/platform/lookups") return json(200, LOOKUPS);
    if (method === "GET" && path === "/api/platform/checklist-picks") return json(200, CHECKLIST_PICKS);
    const picture = /^\/api\/forms\/checklists\/([0-9a-f]{32})\/pictures(?:\/([0-9a-f]{32}))?$/.exec(path);
    if (picture && method === "POST") {
      const key = `tenant/question-pictures/${picture[1]}/${hex(next++)}`;
      return json(200, { key, upload: { url: "https://store.example.test/upload", fields: { key } } });
    }
    if (picture && method === "GET" && picture[2]) return json(200, { url: PICTURE_LINK });
    if (method === "GET" && path === "/api/forms/field-types") return json(200, FIELD_TYPES);
    if (path === "/api/forms/favourites" && method === "GET") return json(200, favourites.filter((f) => !archivedFavourites.has(f.id)));
    if (path === "/api/forms/favourites" && method === "POST") {
      const settings = { ...(body.settings as Record<string, unknown>) };
      if ("id" in settings || "condition" in settings) return problem(422, "invalid_settings", "These field settings are not valid");
      const made: FavouriteOut = { id: hex(next++), name: String(body.name), fieldType: String(body.fieldType), settings, updatedAt: T0 };
      favourites.push(made);
      return json(201, made);
    }
    const fav = path.match(/^\/api\/forms\/favourites\/([0-9a-f]{32})(\/archive)?$/);
    if (fav) {
      const row = favourites.find((f) => f.id === fav[1]);
      if (!row || archivedFavourites.has(row.id)) return problem(404, "not_found", "Favourite not found");
      if (method === "PUT" && !fav[2]) return json(200, Object.assign(row, { name: String(body.name) }));
      if (method === "POST" && fav[2]) {
        archivedFavourites.add(row.id);
        return json(200, row);
      }
    }
    const base = "/api/forms/checklists";
    if (method === "GET" && path === base) {
      const archived = query.get("archived") === "true";
      const search = (query.get("search") ?? "").toLowerCase();
      const status = query.get("status");
      const items = rows.filter(
        (r) =>
          r.archived === archived &&
          r.name.toLowerCase().includes(search) &&
          (!status || (status === "published" ? r.status !== "draft" : r.status === status)) &&
          (!query.get("department") || r.departmentIds.includes(query.get("department")!)) &&
          (!query.get("tag") || r.tagIds.includes(query.get("tag")!)) &&
          (!query.get("owner") || r.ownerUserId === query.get("owner")),
      );
      return json(200, { items, total: items.length, totalPages: 1, page: 1, size: 24 });
    }
    if (method === "POST" && path === base) {
      if (rows.some((r) => !r.archived && r.name.toLowerCase() === String(body.name).toLowerCase())) {
        return problem(409, "duplicate_name", "An active checklist with this name already exists");
      }
      const made = checklist(next++, body as Partial<ChecklistOut>);
      rows.push(made);
      return json(201, made);
    }
    if (method === "POST" && path === `${base}/bulk`) {
      const results = (body.ids as string[]).map((id) => {
        const row = find(id);
        if (!row) return { id, ok: false, code: "not_found", message: "Checklist not found" };
        if (body.action === "archive") {
          if (row.archived) return { id, ok: false, code: "already_archived", message: "Checklist is already archived" };
          row.archived = true;
        }
        if (body.action === "publish") {
          if (row.questionCount === 0) return { id, ok: false, code: "invalid_content", message: "Fix these before publishing" };
          Object.assign(row, { status: "published", publishedVersion: 1, inUse: true });
        }
        if (body.action === "unpublish") row.inUse = false;
        if (body.action === "assign_department") row.departmentIds = [...row.departmentIds, String(body.departmentId)];
        return { id, ok: true, code: null, message: null };
      });
      return json(200, { results });
    }
    const v = path.match(/^\/api\/forms\/checklists\/([0-9a-f]{32})\/versions\/(\d+)(\/to-draft)?$/);
    if (v) {
      const row = find(v[1]!);
      const version = row && (versions.get(row.id) ?? []).find((x) => x.number === Number(v[2]));
      if (!row || !version) return problem(404, "not_found", "Version not found");
      if (method === "GET" && !v[3]) return json(200, version);
      if (method === "POST" && v[3]) {
        const current = draftFor(row);
        if (body.revision !== current.revision) return problem(409, "stale_draft", "Someone else saved this draft. Reload to see their changes.");
        const next = { ...current, hasDraft: true, revision: current.revision + 1, content: version.content };
        drafts.set(row.id, next);
        row.status = "changes";
        return json(200, next);
      }
    }
    const m = path.match(/^\/api\/forms\/checklists\/([0-9a-f]{32})(\/[a-z-]+)?$/);
    if (m) {
      const row = find(m[1]!);
      if (!row) return problem(404, "not_found", "Checklist not found");
      if (method === "GET" && !m[2]) return json(200, row);
      if (method === "PUT" && !m[2]) return json(200, Object.assign(row, body));
      if (method === "GET" && m[2] === "/draft") return json(200, draftFor(row));
      if (method === "PUT" && m[2] === "/draft") {
        const current = draftFor(row);
        if (body.revision !== current.revision) {
          return problem(409, "stale_draft", "Someone else saved this draft. Reload to see their changes.");
        }
        const saved = { ...current, revision: current.revision + 1, hasDraft: true, content: body.content as DraftOut["content"] };
        drafts.set(row.id, saved);
        if (row.status === "published") row.status = "changes";
        return json(200, saved);
      }
      if (method === "POST" && m[2] === "/publish") {
        const current = draftFor(row);
        if (!current.hasDraft) {
          if (row.publishedVersion === null || row.inUse) return problem(409, "no_draft", "There is no draft to publish");
          return json(200, Object.assign(row, { inUse: true, status: "published" }));
        }
        if (typeof body.revision === "number" && body.revision !== current.revision) {
          return problem(409, "stale_draft", "Someone else saved this draft. Reload to see their changes.");
        }
        const problems = problemsOf(current.content as unknown as C);
        if (problems.length) return problem(422, "invalid_content", "Fix these before publishing", { problems });
        const list = versions.get(row.id) ?? [];
        const number = (row.publishedVersion ?? 0) + 1;
        list.push({
          id: hex(9000 + number), number, publishedAt: T0, publishedByName: "Dev User",
          questionCount: 1, sectionCount: 1, maxScore: 1, content: current.content,
        });
        versions.set(row.id, list);
        drafts.set(row.id, { ...current, hasDraft: false, revision: 0 });
        return json(200, Object.assign(row, { status: "published", publishedVersion: number, inUse: true }));
      }
      if (method === "POST" && m[2] === "/unpublish") {
        if (!row.inUse) return problem(409, "not_published", "The checklist is not in use");
        return json(200, Object.assign(row, { inUse: false }));
      }
      if (method === "POST" && m[2] === "/discard-draft") {
        if (row.publishedVersion === null) return problem(409, "never_published", "Archive a checklist that was never published");
        const last = (versions.get(row.id) ?? []).at(-1);
        const current = draftFor(row);
        drafts.set(row.id, { ...current, hasDraft: false, revision: 0, content: last?.content ?? current.content });
        return json(200, Object.assign(row, { status: "published" }));
      }
      if (method === "GET" && m[2] === "/versions") return json(200, (versions.get(row.id) ?? []).map((x) => { const v: Record<string, unknown> = { ...x }; delete v.content; return v; }));
      if (method === "POST" && m[2] === "/archive") return json(200, Object.assign(row, { archived: true }));
      if (method === "POST" && m[2] === "/restore") return json(200, Object.assign(row, { archived: false }));
      if (method === "POST" && m[2] === "/duplicate") {
        const copy = checklist(next++, { name: `Copy of ${row.name}`, departmentIds: row.departmentIds });
        rows.push(copy);
        return json(201, copy);
      }
    }
    return problem(404, "not_found", `No fake route for ${method} ${path}`);
  }

  const apiClient: ApiClient = {
    async fetch(path, init = {}) {
      const url = new URL(path, "http://fake.invalid");
      const method = (init.method ?? "GET").toUpperCase();
      const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
      const call = { method, path: url.pathname, query: url.searchParams, body };
      calls.push(call);
      return handle(call);
    },
  };
  return {
    apiClient,
    calls,
    rows,
    drafts,
    favourites,
    versions,
    failNext: (method: string, prefix: string, response: () => Response) => failures.push({ method, prefix, response }),
  };
}
