import {
  Button,
  ConfirmDialog,
  DataTable,
  DateTimeText,
  Dialog,
  EmptyState,
  ErrorPanel,
  PageHeader,
  Status,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { usePagedList } from "../shared/usePagedList";
import { VIEWER_ZONE } from "../users/ActivityDialog";
import { counted, listChanges, undoChange, type BulkChangeOut } from "./bulkApi";
import { ChangeItems } from "./ChangeItems";

const START = { page: 1, size: 20 };

function changed(c: BulkChangeOut): number {
  const { changed = 0, undone = 0, kept = 0 } = c.counts;
  return changed + undone + kept;
}

const COLUMNS: Column<BulkChangeOut>[] = [
  {
    key: "summary",
    header: "Change",
    render: (c) => (
      <>
        {c.summary}
        <span className="ga-sub">{counted(c.kind, changed(c))}</span>
      </>
    ),
  },
  { key: "createdByName", header: "By" },
  { key: "appliedAt", header: "When", render: (c) => <DateTimeText value={c.appliedAt ?? c.createdAt} timeZone={VIEWER_ZONE} /> },
  {
    key: "status",
    header: "Status",
    render: (c) =>
      c.undoneAt ? (
        <>
          <Status>Undone</Status>
          {c.undoneByName ? <span className="ga-sub">{`by ${c.undoneByName}`}</span> : null}
        </>
      ) : (
        <Status tone="ok">Saved</Status>
      ),
  },
];

/** Changes made to many records at once, and undo for 24 hours (FR-032-07, 08). */
export function PastChangesPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const load = useCallback((q: typeof START, signal: AbortSignal) => listChanges(client, q, signal), [client]);
  const { query, data, loading, error, reload, setPage } = usePagedList(START, load);
  const [open, setOpen] = useState<BulkChangeOut | null>(null);
  const [undoing, setUndoing] = useState<BulkChangeOut | null>(null);
  const [busy, setBusy] = useState(false);

  async function undo() {
    if (!undoing) return;
    setBusy(true);
    try {
      const { counts, kind } = await undoChange(client, undoing.id);
      const kept = counts.kept ? ` ${counted(kind, counts.kept)} left alone.` : "";
      toast.show({ message: `${counted(kind, counts.undone ?? 0)} put back.${kept}`, tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
      setUndoing(null);
    }
  }

  return (
    <>
      <PageHeader title="Past changes" description="Changes made to many locations or people at once. Undo one within 24 hours." />
      {error ? (
        <ErrorPanel title="Could not load past changes" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Past changes"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(c) => c.id}
          rowName={(c) => c.summary}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={
            <EmptyState title="No changes yet" description="Tick locations or people in their lists, then choose Change." />
          }
          rowActions={(c) => (
            <>
              <Button size="sm" aria-label={`See records of ${c.summary}`} onClick={() => setOpen(c)}>
                See records
              </Button>
              {c.canUndo ? (
                <Button size="sm" aria-label={`Undo ${c.summary}`} onClick={() => setUndoing(c)}>
                  Undo
                </Button>
              ) : null}
            </>
          )}
        />
      )}
      {open ? (
        <Dialog
          open
          size="lg"
          title={open.summary}
          onClose={() => setOpen(null)}
          footer={<Button onClick={() => setOpen(null)}>Done</Button>}
        >
          <ChangeItems change={open} />
        </Dialog>
      ) : null}
      <ConfirmDialog
        open={undoing !== null}
        title="Undo this change?"
        message={
          undoing
            ? `${counted(undoing.kind, changed(undoing))} go back to their earlier values. Any edited since are left alone.`
            : ""
        }
        confirmLabel="Undo the change"
        busy={busy}
        onCancel={() => setUndoing(null)}
        onConfirm={() => void undo()}
      />
    </>
  );
}
