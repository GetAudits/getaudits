import type { ChecklistOut } from "../src/api/forms/generated/types.gen";

const T0 = "2026-12-01T09:00:00Z";
const hex = (n: number) => n.toString(16).padStart(32, "0");
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export const DEPT_BAKERY = "0".repeat(29) + "d01";
export const TAG_FOOD = hex(0x7a01);
export const TAG_NIGHT = hex(0x7a02);

export function makeChecklist(n: number, over: Partial<ChecklistOut> = {}): ChecklistOut {
  return {
    id: hex(0xc000 + n),
    name: `Checklist ${n}`,
    description: "",
    status: "published",
    archived: false,
    inUse: true,
    departmentIds: [],
    tagIds: [],
    ownerUserId: hex(1),
    ownerName: "Ada Lovelace",
    publishedVersion: 1,
    questionCount: 3,
    sectionCount: 1,
    maxScore: 3,
    createdAt: T0,
    updatedAt: T0,
    ...over,
  } as ChecklistOut;
}

/** Tag catalogue with ids (GET /tag-categories), for selections by tag. */
export const CATEGORIES = [
  {
    id: hex(0x7c01),
    name: "Area",
    isSystem: false,
    status: 1,
    createdAt: T0,
    updatedAt: T0,
    tags: [
      { id: TAG_FOOD, categoryId: hex(0x7c01), name: "Food", label: "Area: Food", status: 1, createdAt: T0, updatedAt: T0, usage: { locations: 0, users: 0, departments: 0 } },
      { id: TAG_NIGHT, categoryId: hex(0x7c01), name: "Night", label: "Area: Night", status: 1, createdAt: T0, updatedAt: T0, usage: { locations: 0, users: 0, departments: 0 } },
    ],
  },
];

/**
 * In-memory forms checklists: list (search, department, tag), get, bulk assign_department and
 * update. Returns null for paths it does not serve.
 */
export function createFakeChecklists(rows: ChecklistOut[] = [
  makeChecklist(1, { name: "Opening checks", departmentIds: [DEPT_BAKERY], tagIds: [TAG_FOOD] }),
  makeChecklist(2, { name: "Closing checks", tagIds: [TAG_FOOD] }),
  makeChecklist(3, { name: "Fire safety" }),
]) {
  function handle(method: string, path: string, query: URLSearchParams, body: unknown): Response | null {
    if (method === "GET" && path === "/api/forms/checklists") {
      const search = (query.get("search") ?? "").toLowerCase();
      const dept = query.get("department");
      const tag = query.get("tag");
      const items = rows
        .filter((c) => c.name.toLowerCase().includes(search))
        .filter((c) => !dept || c.departmentIds.includes(dept))
        .filter((c) => !tag || c.tagIds.includes(tag));
      const size = Number(query.get("size") ?? 25);
      return json(200, { items: items.slice(0, size), total: items.length, totalPages: 1, page: 1, size });
    }
    if (method === "POST" && path === "/api/forms/checklists/bulk") {
      const b = body as { ids: string[]; departmentId: string };
      const results = b.ids.map((id) => {
        const found = rows.find((c) => c.id === id);
        if (!found) return { id, ok: false, code: "not_found", message: "Checklist not found" };
        if (!found.departmentIds.includes(b.departmentId)) found.departmentIds.push(b.departmentId);
        return { id, ok: true };
      });
      return json(200, { results });
    }
    const one = path.match(/^\/api\/forms\/checklists\/([0-9a-f]{32})$/);
    if (one) {
      const found = rows.find((c) => c.id === one[1]);
      if (!found) return json(404, { error: { code: "not_found", message: "Checklist not found" } });
      if (method === "PUT") Object.assign(found, body as object);
      return json(200, found);
    }
    if (method === "GET" && path === "/api/platform/tag-categories") return json(200, CATEGORIES);
    return null;
  }
  return { rows, handle };
}
