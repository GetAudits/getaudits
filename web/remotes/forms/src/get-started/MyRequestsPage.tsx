import { Button, DataTable, DateTimeText, EmptyState, ErrorPanel, PageHeader, Status, useToast, type Column } from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { Link } from "react-router";
import { useFormsClient } from "../api/client";
import { problemOf } from "../api/errors";
import { LOCAL_ZONE } from "../library/format";
import { usePagedList, type PagedQuery } from "../shared/usePagedList";
import { listRequests, requestFileLink, type RequestOut } from "./getStartedApi";

const INITIAL: PagedQuery = { page: 1, size: 24 };

const TONES: Record<string, "ok" | "bad" | "run" | "wait"> = { received: "wait", in_progress: "run", done: "ok", declined: "bad" };

const COLUMNS: Column<RequestOut>[] = [
  {
    key: "request",
    header: "Request",
    render: (r) => (
      <>
        {r.name ?? r.fileName ?? "Checklist to build"}
        <span className="ga-sub">{r.kind === "build" ? "Build it for me" : "Template request"}</span>
        <span className="ga-sub">{r.notes}</span>
      </>
    ),
  },
  { key: "reference", header: "Reference" },
  { key: "sent", header: "Sent", render: (r) => <DateTimeText value={r.createdAt} timeZone={LOCAL_ZONE} /> },
  { key: "status", header: "Status", render: (r) => <Status tone={TONES[r.status] ?? "run"}>{r.statusLabel}</Status> },
  { key: "reply", header: "Reply", render: (r) => r.reply ?? "" },
  { key: "file", header: "File", render: (r) => <RequestFile request={r} /> },
];

/** Opens the file a request was sent with; the link is asked for when it is needed, as it lasts 5 minutes. */
function RequestFile({ request }: { request: RequestOut }) {
  const client = useFormsClient();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!request.fileName) return null;
  async function open() {
    setBusy(true);
    try {
      const { url } = await requestFileLink(client, request.id);
      window.open(url, "_blank", "noopener");
    } catch (err) {
      toast.show({ tone: "error", message: `${request.fileName} could not be opened. ${problemOf(err).message}` });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Button size="sm" loading={busy} aria-label={`Open ${request.fileName}`} onClick={() => void open()}>
      Open file
    </Button>
  );
}

/** The tenant's template and build requests with their status and support's reply (FR-008-06). */
export function MyRequestsPage({ getStartedPath }: { getStartedPath: string }) {
  const client = useFormsClient();
  const load = useCallback((q: PagedQuery, signal: AbortSignal) => listRequests(client, q.page, q.size, signal), [client]);
  const { query, data, loading, error, reload, setPage } = usePagedList<RequestOut, PagedQuery>(INITIAL, load);
  const rows = data?.items ?? [];
  return (
    <>
      <PageHeader
        title="My requests"
        description="Templates you asked for and checklists you sent us to build."
        actions={
          <Link className="ga-button ga-button--primary ga-button--add" to={`${getStartedPath}?tab=request`}>
            Request a template
          </Link>
        }
      />
      {error ? (
        <ErrorPanel title="Could not load your requests" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="My requests"
          columns={COLUMNS}
          rows={rows}
          getRowId={(r) => r.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          sizeOptions={[12, 24, 48]}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No requests yet" description="Ask for a template, or send us your own checklist to build." action={<Link to={`${getStartedPath}?tab=build`}>Send your checklist</Link>} />}
        />
      )}
    </>
  );
}
