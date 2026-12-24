import { useCan } from "@getaudits/host-contract";
import { Button, ConfirmDialog, DataTable, EmptyState, ErrorPanel, PageHeader, SearchBox, useToast, type Column, type TableQuery } from "@getaudits/ui-kit";
import { useEffect, useState, type ReactNode } from "react";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import type { Actions } from "../features";
import { Tabs } from "@getaudits/ui-kit";

type Row = { id: string; name?: string; message?: string; archived: boolean };

export const PAGE_SIZES = [10, 25, 50];

export type ArchivableListProps<T extends Row> = {
  title: string;
  /** Plural noun, for example "templates". */
  noun: string;
  addLabel: string;
  idPrefix: string;
  actions: Actions;
  load: (archived: boolean, signal: AbortSignal) => Promise<T[]>;
  columns: Column<T>[];
  archive: (id: string) => Promise<unknown>;
  restore: (id: string) => Promise<unknown>;
  onAdd: () => void;
  onEdit: (row: T) => void;
  /** Bump to reload after a save. */
  version: number;
  /** False while the editor's pick lists load. */
  ready?: boolean;
  archiveMessage: string;
  restoreMessage: string;
  /** Shown under the header, for example a pick list error. */
  notice?: ReactNode;
  /** Rows that may not be archived (default templates in use, for example). */
  mayArchive?: (row: T) => boolean;
  /** More buttons for an active row, after Change (Send test for webhooks, for example). */
  extraActions?: (row: T) => ReactNode;
};

const label = (r: Row) => r.name ?? r.message ?? "this item";

/** Active and Archived tabs of one kind of setting, with search, add, change, archive and restore. */
export function ArchivableList<T extends Row>(p: ArchivableListProps<T>) {
  const toast = useToast();
  const canCreate = useCan(p.actions.create);
  const canEdit = useCan(p.actions.edit);
  const canArchive = useCan(p.actions.archive);
  const [archived, setArchived] = useState(false);
  const [rows, setRows] = useState<T[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState({ page: 1, size: 25 });
  const [move, setMove] = useState<{ row: T; verb: "archive" | "restore" } | null>(null);
  const [busy, setBusy] = useState(false);
  const { load, version } = p;

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    setRows(null);
    load(archived, controller.signal).then(setRows, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [load, archived, attempt, version]);

  async function confirm() {
    if (!move) return;
    setBusy(true);
    try {
      await (move.verb === "archive" ? p.archive(move.row.id) : p.restore(move.row.id));
      toast.show({ tone: "success", message: `${label(move.row)} ${move.verb === "archive" ? "archived" : "restored"}` });
      setMove(null);
      setAttempt((n) => n + 1);
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  }

  const text = search.trim().toLowerCase();
  const shown = (rows ?? []).filter((r) => !text || label(r).toLowerCase().includes(text));
  const ready = p.ready ?? true;

  return (
    <>
      <PageHeader title={p.title} actions={canCreate ? <Button variant="primary" disabled={!ready} onClick={p.onAdd}>{p.addLabel}</Button> : null} />
      {p.notice}
      <Tabs
        label={p.title}
        idPrefix={p.idPrefix}
        tabs={[
          { key: "active", label: "Active" },
          { key: "archived", label: "Archived" },
        ]}
        value={archived ? "archived" : "active"}
        onChange={(k) => {
          setArchived(k === "archived");
          setPage((s) => ({ ...s, page: 1 }));
        }}
      />
      <div id={`${p.idPrefix}-panel`} role="tabpanel" aria-labelledby={`${p.idPrefix}-tab-${archived ? "archived" : "active"}`}>
        <SearchBox label={`Search ${p.noun}`} placeholder="Name" onSearch={(s) => { setSearch(s); setPage((x) => ({ ...x, page: 1 })); }} />
        {error ? (
          <ErrorPanel title={`Could not load ${p.noun}`} message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
        ) : (
          <DataTable
            caption={archived ? `Archived ${p.noun}` : `Active ${p.noun}`}
            columns={p.columns}
            rows={shown.slice((page.page - 1) * page.size, page.page * page.size)}
            getRowId={(r) => r.id}
            page={page.page}
            size={page.size}
            total={shown.length}
            sizeOptions={PAGE_SIZES}
            onChange={(t: TableQuery) => setPage({ page: t.page, size: t.size })}
            loading={rows === null}
            emptyState={<EmptyState title={text ? `No ${p.noun} match the search` : `No ${archived ? "archived " : ""}${p.noun} yet`} />}
            rowActions={(r) =>
              r.archived ? (
                canArchive ? (
                  <Button size="sm" variant="secondary" aria-label={`Restore ${label(r)}`} onClick={() => setMove({ row: r, verb: "restore" })}>
                    Restore
                  </Button>
                ) : null
              ) : (
                <>
                  {canEdit && ready ? (
                    <Button size="sm" variant="secondary" aria-label={`Change ${label(r)}`} onClick={() => p.onEdit(r)}>
                      Change
                    </Button>
                  ) : null}
                  {p.extraActions?.(r)}
                  {canArchive && (p.mayArchive?.(r) ?? true) ? (
                    <Button size="sm" variant="secondary" aria-label={`Archive ${label(r)}`} onClick={() => setMove({ row: r, verb: "archive" })}>
                      Archive
                    </Button>
                  ) : null}
                </>
              )
            }
          />
        )}
      </div>
      {move ? (
        <ConfirmDialog
          open
          title={`${move.verb === "archive" ? "Archive" : "Restore"} ${label(move.row)}?`}
          message={move.verb === "archive" ? p.archiveMessage : p.restoreMessage}
          confirmLabel={move.verb === "archive" ? "Archive" : "Restore"}
          tone={move.verb === "archive" ? "danger" : "primary"}
          busy={busy}
          onConfirm={() => void confirm()}
          onCancel={() => setMove(null)}
        />
      ) : null}
    </>
  );
}
