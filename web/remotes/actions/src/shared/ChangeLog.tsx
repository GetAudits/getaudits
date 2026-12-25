import { DataTable, ErrorPanel, formatInZone, type Column, type TableQuery } from "@getaudits/ui-kit";
import { useCallback } from "react";
import type { ActivityOut, PageActivityOut } from "../api/generated/actions/types.gen";
import { usePagedList } from "./usePagedList";

const VERB: Record<string, string> = {
  create: "Added",
  update: "Changed",
  archive: "Archived",
  restore: "Restored",
  make_default: "Made default",
};

const ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

function words(key: string): string {
  const spaced = key.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

/** Which values changed, by name; settings are listed by their own parts. */
export function changedParts(before: Record<string, unknown> | null, after: Record<string, unknown> | null): string[] {
  if (!before || !after) return [];
  const out: string[] = [];
  for (const key of Object.keys(after)) {
    if (["version", "updatedAt", "updated_at", "updatedBy", "updated_by", "updatedByName", "updated_by_name"].includes(key)) continue;
    const a = after[key];
    const b = before[key];
    if (JSON.stringify(a) === JSON.stringify(b)) continue;
    if (key === "settings" && a && b && typeof a === "object" && typeof b === "object") {
      out.push(...changedParts(b as Record<string, unknown>, a as Record<string, unknown>));
    } else {
      out.push(words(key));
    }
  }
  return out;
}

export type ChangeLogProps = {
  caption: string;
  load: (page: number, size: number, signal: AbortSignal) => Promise<PageActivityOut>;
  /** Names of the records, by id, for the "What" column. */
  nameOf?: (entityId: string) => string | undefined;
};

/** A change log: who did what, when, and which values changed (FR-006-23, 24). */
export function ChangeLog({ caption, load, nameOf }: ChangeLogProps) {
  const loader = useCallback((q: { page: number; size: number }, signal: AbortSignal) => load(q.page, q.size, signal), [load]);
  const { query, data, loading, error, reload, setPage } = usePagedList({ page: 1, size: 25 }, loader);
  const columns: Column<ActivityOut>[] = [
    {
      key: "at",
      header: "When",
      render: (a) => {
        const t = formatInZone(a.at, ZONE);
        return t ? <time dateTime={t.iso}>{`${t.text} ${t.zoneName}`}</time> : a.at;
      },
    },
    { key: "who", header: "Who", render: (a) => a.userName ?? "System" },
    {
      key: "what",
      header: "What",
      render: (a) => {
        const name = nameOf?.(a.entityId) ?? (a.after?.name as string | undefined) ?? (a.before?.name as string | undefined);
        return `${VERB[a.action] ?? words(a.action)}${name ? `: ${name}` : ""}`;
      },
    },
    {
      key: "changes",
      header: "Changes",
      render: (a) => {
        const parts = changedParts(a.before, a.after);
        return parts.length ? parts.join(", ") : "None listed";
      },
    },
  ];
  if (error) return <ErrorPanel title="Could not load the change log" message={error.message} code={error.code} onRetry={reload} />;
  return (
    <DataTable
      views={false}
      caption={caption}
      columns={columns}
      rows={data?.items ?? []}
      getRowId={(a) => a.id}
      page={query.page}
      size={query.size}
      total={data?.total ?? 0}
      onChange={(t: TableQuery) => setPage(t.page, t.size)}
      loading={loading}
    />
  );
}
